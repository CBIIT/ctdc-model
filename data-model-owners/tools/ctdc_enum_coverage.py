#!/usr/bin/env python3
"""
ctdc_enum_coverage.py: coverage check for CTDC data model changes that move a
property from free text (Type:) to a value list (Enum: reference).

What it answers, per property the model change converts:
  1. Does CTDC hold ANY data for this property today?  (Rulebook escape hatch 1)
  2. If yes, is every distinct value in the data inside the new value list?
     (Rulebook section 4.4 coverage check)

Where the data comes from:
  * Observed values: the public CTDC GraphQL API, the same resolvers the portal
    uses for the study page Clinical Data tab (clinicalData, clinicalTrialData)
    and the Explore tables (participantOverview, biospecimenOverview,
    fileOverview). The API is a projection of the graph: it only exposes some
    properties. Anything it cannot see is reported as NOT_IN_API, and a Cypher
    query is written for it so it can be checked directly in Memgraph.
  * Permissible values: STS v2 (/terms/cde-pvs/{code}/{version}/pvs). STS is
    reachable only on the NIH VPN.

Usage (from your Mac, on VPN). Compare against the LAST RELEASE TAG, not develop
(Rulebook 3: classify the net diff against the last release):
  R=https://raw.githubusercontent.com/CBIIT/ctdc-model
  python3 data-model-owners/tools/ctdc_enum_coverage.py \
      --old $R/4.8.0/model-desc/ctdc_model_properties_file.yaml \
      --new $R/CTDC-2214/model-desc/ctdc_model_properties_file.yaml \
      --old-model $R/4.8.0/model-desc/ctdc_model_file.yaml \
      --new-model $R/CTDC-2214/model-desc/ctdc_model_file.yaml \
      --out ./coverage-CTDC-2214

Optional:
  --old-model / --new-model  model files (nodes and relationships), so node,
                          Props and relationship changes are classified too
  --base-version 4.8.0    last released version (default: --old-model Version)
  --token "$CTDC_TOKEN"   optional Bearer token (metadata is open; not needed)
  --observed-json FILE    Skip GraphQL and use a saved observed.json.
  --pvs-json FILE         Skip STS and use a saved pvs.json.
  --no-sts                Do not call STS (report observed values only).
  --graph-json FILE       Results of not_in_api.cypher, as {"prop": {"value": count}}.
                          A property with no records is {}. Resolves PENDING items.

Outputs in --out:
  coverage.md       version recommendation plus one row per converted property
  changes.csv       every change classified against the Rulebook, with evidence
  coverage.csv      same, machine-readable
  gaps.csv          every observed value missing from its new list
  observed.json     raw observed values (property -> value -> count, studies)
  pvs.json          raw permissible values pulled from STS
  not_in_api.cypher Rulebook coverage queries for properties the API cannot see

Read-only: the script only issues GraphQL queries and HTTP GETs.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import os
import sys
from collections import defaultdict
from pathlib import Path

try:
    import requests
    import yaml
except ImportError:
    sys.exit("Needs requests and pyyaml: python3 -m pip install requests pyyaml")

GRAPHQL_URL = "https://clinical.datacommons.cancer.gov/v1/graphql/"  # trailing slash required
STS_URL = os.environ.get("STS_URL", "https://sts.cancer.gov/v2")
PAGE = 1000
NULLS = {None, ""}

# ---------------------------------------------------------------------------
# Where each property can be read in the public API.
# Keys are model property handles; values are (source, node_key) where source is
# one of the harvest groups below. Verified against the production bundle and
# live endpoint on 2026-12-10. Extend this map when the API exposes more fields.
# ---------------------------------------------------------------------------
CLINICAL_FIELDS = {
    # clinicalData(study_id) -> diagnosisNodeData / participantStatusNodeData
    "diagnosisNodeData": ["meddra_disease_code", "snomed_disease_term", "snomed_disease_code",
                          "primary_diagnosis_disease_group", "primary_disease_site",
                          "histology", "histological_subtype", "ctep_disease_term"],
    "participantStatusNodeData": ["off_study", "off_study_reason", "survival_status"],
}
TRIAL_FIELDS = {
    # clinicalTrialData(study_id) -> therapy / surgery / radiotherapy node data
    "therapyNodeData": ["therapy_type", "therapy_category", "current_response_to_therapy",
                        "best_response_to_therapy", "off_treatment", "off_treatment_reason",
                        "planned_dose_units", "therapy_dose_units", "therapy_frequency",
                        "dose_changes_delays", "therapy_name"],
    "surgeryNodeData": ["surgical_procedure_therapeutic", "surgical_procedure",
                        "extent_of_residual_disease"],
    "radiotherapyNodeData": ["radiation_extent", "radiological_procedure", "radiation_frequency"],
}
TABLE_FIELDS = {
    "participantOverview": ["sex", "race", "ethnicity", "carcinogen_exposure",
                            "stage_of_disease", "tumor_grade", "survival_status"],
    "biospecimenOverview": ["specimen_category", "tissue_category", "assessment_timepoint",
                            "anatomical_collection_site", "specimen_type"],
    "fileOverview": ["data_file_format", "data_file_checksum_type",
                     "data_file_compression_status", "data_file_type"],
}


EXTRA_VISIBLE: set[str] = set()  # properties supplied from Memgraph exports (--graph-json)


def api_visible() -> set[str]:
    s = set(EXTRA_VISIBLE)
    for group in (CLINICAL_FIELDS, TRIAL_FIELDS, TABLE_FIELDS):
        for fields in group.values():
            s.update(fields)
    return s


# ---------------------------------------------------------------------------
# Model parsing
# ---------------------------------------------------------------------------
def load_yaml(src: str) -> dict:
    if src.startswith("http"):
        r = requests.get(src, timeout=60)
        r.raise_for_status()
        return yaml.safe_load(r.text)
    return yaml.safe_load(Path(src).read_text())


def enum_ref(pdef: dict):
    """Return (shape, ref) if the property's values come from one reference."""
    t = pdef.get("Type")
    if isinstance(t, dict) and isinstance(t.get("item_type"), list):
        items = t["item_type"]
        if items and isinstance(items[0], dict) and "Code" in items[0]:
            return "list", items[0]
    e = pdef.get("Enum")
    if isinstance(e, list) and e and isinstance(e[0], dict) and "Code" in e[0]:
        return "scalar", e[0]
    return None


def value_source(pdef: dict) -> str:
    """Short label for what validates the property (Rulebook 1.1)."""
    if not pdef:
        return "absent"
    r = enum_ref(pdef)
    if r:
        return f"ref {r[1].get('Origin')}:{r[1].get('Code')} v{r[1].get('Version')}"
    if isinstance(pdef.get("Enum"), list):
        return "literal Enum"
    t = pdef.get("Type")
    if isinstance(t, dict):
        return f"list<{t.get('item_type')}>"
    return f"Type: {t}"


def use_null_cde(pdef: dict) -> bool:
    for t in pdef.get("Term") or []:
        if isinstance(t, dict) and t.get("useNullCDE"):
            return True
    return False


def converted_props(old: dict, new: dict) -> list[dict]:
    """Properties whose value source changed to a list (reference or literal Enum)."""
    o = old.get("PropDefinitions", old)
    n = new.get("PropDefinitions", new)
    out = []
    for handle, pdef in n.items():
        if handle not in o:
            continue  # brand-new property: nothing loaded can break
        r = enum_ref(pdef)
        before, after = value_source(o.get(handle, {})), value_source(pdef)
        if before == after:
            continue
        if not r:
            if isinstance(pdef.get("Enum"), list):
                lit = [str(v) for v in pdef["Enum"]]
                out.append({"property": handle, "shape": "scalar", "origin": "literal",
                            "code": handle, "version": "-", "ref_label": "", "literal": lit,
                            "before": before, "after": after,
                            "type_change": not str(before).startswith(("Type: string", "list<string", "ref", "literal")),
                            "req": pdef.get("Req"), "useNullCDE": use_null_cde(pdef)})
            continue
        shape, ref = r
        out.append({
            "property": handle,
            "shape": shape,
            "origin": str(ref.get("Origin")),
            "code": str(ref.get("Code")),
            "version": str(ref.get("Version")),
            "ref_label": ref.get("Value", ""),
            "before": before,
            "after": after,
            "type_change": not str(before).startswith(("Type: string", "list<string", "ref", "literal")),
            "req": pdef.get("Req"),
            "useNullCDE": use_null_cde(pdef),
        })
    return out


# ---------------------------------------------------------------------------
# GraphQL harvest
# ---------------------------------------------------------------------------
class Api:
    def __init__(self, token: str | None):
        self.s = requests.Session()
        self.s.headers["Content-Type"] = "application/json"
        if token:
            self.s.headers["Authorization"] = f"Bearer {token}"
        self.errors: list[str] = []

    def q(self, query: str, variables: dict | None = None, where: str = ""):
        r = self.s.post(GRAPHQL_URL, json={"query": query, "variables": variables or {}}, timeout=180)
        r.raise_for_status()
        j = r.json()
        if j.get("errors"):
            self.errors.append(f"{where}: {json.dumps(j['errors'])[:300]}")
        return j.get("data") or {}


def studies(api: Api) -> dict[str, str]:
    d = api.q("{ searchParticipants { filterParticipantCountByStudyShortName { group subjects } } }",
              where="study list")
    names = [g["group"] for g in d["searchParticipants"]["filterParticipantCountByStudyShortName"]]
    out = {}
    for s in names:
        d = api.q("query($s:[String]){ participantOverview(study_short_name:$s, first:1){ study_id } }",
                  {"s": [s]}, where=f"study_id {s}")
        rows = d.get("participantOverview") or []
        if rows:
            out[s] = rows[0]["study_id"]
    return out


def harvest(api: Api) -> dict:
    """observed[prop][value] = {"n": records, "studies": [...]}; '<null>' tracked separately."""
    obs: dict = defaultdict(lambda: defaultdict(lambda: {"n": 0, "studies": set()}))

    def add(prop, val, study):
        vals = val if isinstance(val, list) else [val]
        if isinstance(val, list) and not val:
            vals = [None]
        for v in vals:
            key = "<null>" if v in NULLS else str(v)
            obs[prop][key]["n"] += 1
            obs[prop][key]["studies"].add(study)

    st = studies(api)
    print(f"  studies: {', '.join(f'{k} ({v})' for k, v in st.items())}")

    def block(group):
        return " ".join(f"{node} {{ {' '.join(f)} }}" for node, f in group.items())

    cq = ("query($id:[String]){ clinicalData(study_id:$id){ " + block(CLINICAL_FIELDS) + " } "
          "clinicalTrialData(study_id:$id){ " + block(TRIAL_FIELDS) + " } }")

    for short, sid in st.items():
        d = api.q(cq, {"id": [sid]}, where=f"clinical {short}")
        for root in ("clinicalData", "clinicalTrialData"):
            recs = d.get(root) or []
            recs = recs if isinstance(recs, list) else [recs]
            for rec in recs:
                for node, rows in (rec or {}).items():
                    for row in rows or []:
                        for p, v in row.items():
                            add(p, v, short)
        for res, fields in TABLE_FIELDS.items():
            off = 0
            while True:
                d = api.q(
                    f"query($s:[String],$o:Int){{ {res}(study_short_name:$s, first:{PAGE}, offset:$o){{ {' '.join(fields)} }} }}",
                    {"s": [short], "o": off}, where=f"{res} {short}")
                rows = d.get(res) or []
                for row in rows:
                    for p, v in row.items():
                        add(p, v, short)
                if len(rows) < PAGE:
                    break
                off += PAGE
        print(f"  harvested {short}")

    return {p: {v: {"n": o["n"], "studies": sorted(o["studies"])} for v, o in m.items()} for p, m in obs.items()}


# ---------------------------------------------------------------------------
# STS
# ---------------------------------------------------------------------------
def _collect_values(obj, acc: set):
    if isinstance(obj, dict):
        for k in ("value", "Value", "permissibleValue"):
            if isinstance(obj.get(k), str):
                acc.add(obj[k])
        for v in obj.values():
            if isinstance(v, (list, dict)):
                _collect_values(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _collect_values(v, acc)


# caDSR NullCDE: when a property's caDSR Term sets useNullCDE, MDB adds these values to the
# property's list when STS and the Data Hub serve it. EDP-backed properties do not get them
# (null values have to be part of the EDP itself).
NULL_CDE = {"origin": "caDSR", "code": "16476366", "version": "1"}
NULL_KEY = f"{NULL_CDE['origin']}:{NULL_CDE['code']}:{NULL_CDE['version']}"


def gets_null_cde(row: dict) -> bool:
    return bool(row.get("useNullCDE")) and row.get("origin") in ("caDSR", "literal")


def fetch_pvs(refs: list[dict]) -> dict:
    out = {}
    s = requests.Session()
    if any(gets_null_cde(r) for r in refs):
        refs = list(refs) + [dict(NULL_CDE, property="(NullCDE)")]
    for r in refs:
        key = f"{r['origin']}:{r['code']}:{r['version']}"
        if key in out:
            continue
        if r["origin"] == "literal":
            out[key] = {"status": "ok", "values": sorted(set(r["literal"]))}
            continue
        if r["origin"] != "caDSR":
            out[key] = {"status": "EDP: check bento-edps / STS edps route by hand", "values": []}
            continue
        vals: set = set()
        status = "ok"
        skip = 0
        try:
            while True:
                url = f"{STS_URL}/terms/cde-pvs/{r['code']}/{r['version']}/pvs"
                resp = s.get(url, params={"skip": skip, "limit": 500}, timeout=60)
                if resp.status_code == 404:
                    status = "404: CDE/version not in STS"
                    break
                resp.raise_for_status()
                before = len(vals)
                _collect_values(resp.json(), vals)
                if len(vals) - before < 500:
                    break
                skip += 500
        except requests.RequestException as e:
            status = f"STS error: {e.__class__.__name__} (on VPN?)"
        if status == "ok" and not vals:
            status = "no PVs returned (non-enumerated CDE?)"
        if status == "ok" and all(v.startswith("http") for v in vals):
            status = "PVs are URLs (external vocabulary): cannot check by value"
        out[key] = {"status": status, "values": sorted(vals)}
    return out



# ---------------------------------------------------------------------------
# SemVer recommendation (CTDC Data Model Versioning Rulebook, sections 4 to 6)
# ---------------------------------------------------------------------------
LEVEL = {"PATCH": 0, "MINOR": 1, "MAJOR": 2}
MUL_RANK = {"many_to_many": 3, "one_to_many": 2, "many_to_one": 2, "one_to_one": 1}


def _semantic(pdef: dict) -> dict:
    """Property definition with label-only keys removed, for PATCH detection."""
    d = json.loads(json.dumps(pdef, default=str))
    for k in ("Desc", "Tags"):
        d.pop(k, None)
    for t in d.get("Term") or []:
        if isinstance(t, dict):
            t.pop("Tags", None)
            t.pop("Value", None)
    for holder in (d.get("Enum"), (d.get("Type") or {}).get("item_type") if isinstance(d.get("Type"), dict) else None):
        if isinstance(holder, list):
            for e in holder:
                if isinstance(e, dict):
                    e.pop("Value", None)
    return d


def _terms(pdef):
    return sorted((str(t.get("Code")), str(t.get("Version"))) for t in pdef.get("Term") or [] if isinstance(t, dict))


def _ref_matches_term(vsrc: str, pdef: dict) -> bool:
    """True when an Enum reference ("ref caDSR:<code> v<version>") names the same CDE and
    version as a Term entry of the old definition. The Portal already validated against
    that Term CDE's list (Rulebook 1.1), so the conversion changes no accepted values."""
    m = re.match(r"ref caDSR:(\S+) v(\S+)", vsrc)
    return bool(m) and (m.group(1), m.group(2)) in _terms(pdef)


def _req(pdef):
    v = pdef.get("Req")
    return {True: "Yes", False: "No"}.get(v, str(v) if v is not None else "No")


def classify_props(old: dict, new: dict, new_node_props: set | None = None) -> list[dict]:
    """One entry per change: level, rule, property, hatch ('no_data', 'coverage' or None).
    new_node_props: properties that appear only on nodes added in this change."""
    new_node_props = new_node_props or set()
    o = old.get("PropDefinitions", old)
    n = new.get("PropDefinitions", new)
    ch = []

    def add(prop, level, rule, hatch=None):
        ch.append({"scope": "property", "item": prop, "level": level, "rule": rule, "hatch": hatch})

    for p in sorted(set(o) - set(n)):
        add(p, "MAJOR", "Property definition removed (4.2)", "no_data")
    for p in sorted(set(n) - set(o)):
        if p in new_node_props:
            add(p, "MINOR", "Property of a newly added node (4.1: node added)")
        elif _req(n[p]) == "Yes":
            add(p, "MAJOR", "Required property added (4.2)")
        else:
            add(p, "MINOR", "Optional property added (4.2)")
    for p in sorted(set(o) & set(n)):
        a, b = o[p], n[p]
        if a == b:
            continue
        if _semantic(a) == _semantic(b):
            add(p, "PATCH", "Description, tags or labels only (4.5)")
            continue
        found = False
        ra, rb = _req(a), _req(b)
        if ra != rb:
            found = True
            if rb == "Yes":
                add(p, "MAJOR", f"Req tightened {ra} to {rb} (4.2)", "no_data")
            else:
                add(p, "MINOR", f"Req loosened {ra} to {rb} (4.2)")
        va, vb = value_source(a), value_source(b)
        if va != vb:
            found = True
            a_free = va.startswith(("Type: string", "list<string"))
            a_typed = va.startswith(("Type:", "list<")) and not a_free
            b_list = vb.startswith(("ref", "literal"))
            if a_typed and b_list:
                add(p, "MAJOR", f"Type change {va} to {vb} (4.2: every Type change)", "no_data")
            elif a_free and b_list and _ref_matches_term(vb, a):
                add(p, "MINOR", f"Enum names the Term CDE: {va} to {vb}; accepted values unchanged (1.1, 4.4)")
            elif a_free and b_list:
                add(p, "MAJOR", f"Free text to value list: {va} to {vb} (4.4)", "coverage")
            elif va.startswith(("ref", "literal")) and vb.startswith("Type: string"):
                add(p, "MINOR", f"Value list relaxed to free text (4.4, 5.5: escalate if it backs a facet)")
            elif va.startswith("ref EDP") or (va.startswith("ref CRDC") and vb.startswith("ref CRDC")
                                              and va.split(" v")[0] == vb.split(" v")[0]):
                add(p, "MINOR", f"EDP version moved {va} to {vb} (4.4)")
            elif va.startswith("literal") and vb.startswith("literal"):
                ea, eb = set(map(str, a["Enum"])), set(map(str, b["Enum"]))
                if ea - eb:
                    add(p, "MAJOR", f"Enum values removed or respelled: {sorted(ea - eb)[:5]} (5.2 to 5.4)", "no_data")
                elif eb - ea:
                    add(p, "MINOR", "Enum values added (5.1)")
                else:
                    add(p, "PATCH", "Enum reordered (5.7)")
            elif va.startswith(("ref", "literal")) and vb.startswith(("ref", "literal")):
                add(p, "MAJOR", f"Value source swapped {va} to {vb} (4.4)", "coverage")
            else:
                add(p, "MAJOR", f"Type change {va} to {vb} (4.2)", "no_data")
        na, nb = use_null_cde(a), use_null_cde(b)
        if na != nb:
            found = True
            has_list = vb.startswith(("ref", "literal"))
            if not has_list:
                add(p, "PATCH", "useNullCDE changed on a free-text property (4.4)")
            elif nb:
                add(p, "MINOR", "useNullCDE added (4.4)")
            else:
                add(p, "MAJOR", "useNullCDE removed from a value-list property (4.4)", "no_data")
        if _terms(a) != _terms(b):
            found = True
            add(p, "MINOR", f"Term CDE changed {_terms(a)} to {_terms(b)} (4.4; MAJOR if it redefines the property)")
        if not found:
            add(p, "MINOR", "Other definition change: review by hand (round up if unsure, 6)")
    return ch


def classify_model(old: dict, new: dict) -> list[dict]:
    ch = []
    on, nn = old.get("Nodes", {}) or {}, new.get("Nodes", {}) or {}
    newprops = new.get("_props", {})

    def add(item, level, rule, hatch=None):
        ch.append({"scope": "model", "item": item, "level": level, "rule": rule, "hatch": hatch})

    for x in sorted(set(on) - set(nn)):
        add(x, "MAJOR", "Node removed or renamed (4.1)", "node_no_data")
    for x in sorted(set(nn) - set(on)):
        add(x, "MINOR", "Node added (4.1)")
    for x in sorted(set(on) & set(nn)):
        pa, pb = set(on[x].get("Props") or []), set(nn[x].get("Props") or [])
        for p in sorted(pa - pb):
            add(f"{x}.{p}", "MAJOR", "Property removed from node (4.1)", "no_data")
        for p in sorted(pb - pa):
            req = _req(newprops.get(p, {}))
            add(f"{x}.{p}", "MAJOR" if req == "Yes" else "MINOR", f"Property attached to node, Req {req} (4.1)")
        ta, tb = (on[x].get("Tags") or {}), (nn[x].get("Tags") or {})
        if ta.get("Template") != tb.get("Template"):
            add(x, "MINOR", "Template tag changed (4.1)")
        elif ta != tb or on[x].get("Desc") != nn[x].get("Desc"):
            add(x, "PATCH", "Node tags or description (4.1)")

    def ends(m):
        out = {}
        for rel, spec in (m.get("Relationships") or {}).items():
            for e in spec.get("Ends") or []:
                out[(rel, e.get("Src"), e.get("Dst"))] = e.get("Mul") or spec.get("Mul") or "many_to_many"
        return out
    ea, eb = ends(old), ends(new)
    for k in sorted(set(ea) - set(eb), key=str):
        add(" ".join(map(str, k)), "MAJOR", "Relationship end removed or redirected (4.3)", "node_no_data")
    for k in sorted(set(eb) - set(ea), key=str):
        add(" ".join(map(str, k)), "MINOR", "Relationship end added (4.3)")
    for k in sorted(set(ea) & set(eb), key=str):
        if ea[k] != eb[k]:
            tighter = MUL_RANK.get(eb[k], 3) < MUL_RANK.get(ea[k], 3)
            add(" ".join(map(str, k)), "MAJOR" if tighter else "MINOR",
                f"Multiplicity {ea[k]} to {eb[k]} (4.3)", "node_no_data" if tighter else None)
    return ch


def resolve(changes: list[dict], report_by_prop: dict, observed: dict) -> None:
    """Apply escape hatches using the evidence gathered. Adds 'effective' and 'evidence'."""
    vis = api_visible()
    for c in changes:
        c["effective"], c["evidence"] = c["level"], ""
        prop = c["item"].split(".")[-1]
        if c["level"] != "MAJOR" or not c["hatch"]:
            continue
        if c["hatch"] == "node_no_data":
            c["evidence"] = "PENDING: count node records in Memgraph"
            c["pending"] = True
            continue
        vals = {k for k in (observed.get(prop) or {}) if k != "<null>"}
        r = report_by_prop.get(prop)
        if prop not in vis:
            c["evidence"] = "PENDING: not in API, run Cypher"
            c["pending"] = True
        elif not vals:
            c["effective"], c["evidence"] = "MINOR", "Escape hatch 1: no records found" + (" (Memgraph)" if prop in EXTRA_VISIBLE else " in the API (confirm with the Cypher count)")
        elif c["hatch"] == "coverage" and r and r["verdict"] == "FULL_COVERAGE":
            c["effective"], c["evidence"] = "MINOR", "Escape hatch 2: full coverage"
        elif c["hatch"] == "coverage" and r and r["verdict"] == "PVS_UNAVAILABLE":
            c["evidence"] = f"PENDING: value list unreadable ({r['pv_status']})"
            c["pending"] = True
        else:
            c["evidence"] = "Holds data" + (f": {r['verdict']}" if r else "")


def bump(base: str, level: str) -> str:
    x, y, z = (int(t) for t in base.lstrip("v").split(".")[:3])
    return {"MAJOR": f"{x + 1}.0.0", "MINOR": f"{x}.{y + 1}.0", "PATCH": f"{x}.{y}.{z + 1}"}[level]


def recommend(changes: list[dict], base: str) -> dict:
    if not changes:
        return {"now": None, "best": None}
    now = max(changes, key=lambda c: LEVEL[c["effective"]])["effective"]
    best = max((("MINOR" if c.get("pending") else c["effective"]) for c in changes), key=LEVEL.get)
    drivers = [c for c in changes if c["effective"] == "MAJOR" and not c.get("pending")]
    return {"base": base, "now": now, "now_version": bump(base, now),
            "best": best, "best_version": bump(base, best),
            "hard_major": drivers, "pending": [c for c in changes if c.get("pending")]}


# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
def verdict(row, observed, pvinfo):
    prop = row["property"]
    if prop not in api_visible():
        return "NOT_IN_API", [], []
    vals = {v: o for v, o in (observed.get(prop) or {}).items() if v != "<null>"}
    if not vals:
        return "NO_DATA", [], []
    if pvinfo is None or pvinfo["status"] != "ok":
        return "PVS_UNAVAILABLE", [], []
    pv = set(pvinfo["values"])
    pv_lower = {v.lower(): v for v in pv}
    missing = [v for v in vals if v not in pv]
    case_only = [v for v in missing if v.lower() in pv_lower]
    if not missing:
        return "FULL_COVERAGE", [], []
    if len(case_only) == len(missing):
        return "CASE_ONLY_GAPS", missing, case_only
    return "GAPS", missing, case_only


REPORT_FIELDS = ["property", "before", "origin", "code", "version", "type_change", "useNullCDE",
                 "verdict", "distinct_values", "records_with_value", "studies", "pv_status",
                 "pv_count", "missing_values"]

CYPHER = """// {prop}: rows with a value, then distinct values (Rulebook 4.4)
MATCH (n) WHERE n.{prop} IS NOT NULL RETURN labels(n) AS node, count(*) AS records;
MATCH (n) WHERE n.{prop} IS NOT NULL
RETURN DISTINCT n.{prop} AS value, count(*) AS records ORDER BY value;
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--old", required=True, help="properties YAML before the change (path or URL)")
    ap.add_argument("--new", required=True, help="properties YAML after the change (path or URL)")
    ap.add_argument("--old-model", help="model file (nodes/relationships) at the last release tag")
    ap.add_argument("--new-model", help="model file (nodes/relationships) after the change")
    ap.add_argument("--base-version", help="last released version, e.g. 4.8.0 (default: --old-model Version)")
    ap.add_argument("--out", default="./coverage-report")
    ap.add_argument("--token", default=os.environ.get("CTDC_TOKEN"))
    ap.add_argument("--observed-json")
    ap.add_argument("--pvs-json")
    ap.add_argument("--no-sts", action="store_true")
    ap.add_argument("--graph-json", help="Memgraph results for NOT_IN_API properties: "
                    '{"prop": {"value": count, ...}, ...}; use {} for a property with zero records')
    a = ap.parse_args()

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    old_props, new_props = load_yaml(a.old), load_yaml(a.new)
    rows = converted_props(old_props, new_props)
    print(f"{len(rows)} properties change value source")

    api_errors: list[str] = []
    if a.observed_json:
        observed = json.loads(Path(a.observed_json).read_text())
    else:
        print("Harvesting observed values from the CTDC GraphQL API ...")
        api = Api(a.token)
        observed = harvest(api)
        api_errors = api.errors
    if a.graph_json:
        g = json.loads(Path(a.graph_json).read_text())
        for prop, vals in g.items():
            EXTRA_VISIBLE.add(prop)
            observed[prop] = {str(v): {"n": int(n), "studies": ["graph"]} for v, n in vals.items()}
        print(f"Merged Memgraph results for {len(g)} properties")
    (out / "observed.json").write_text(json.dumps(observed, indent=1, sort_keys=True))

    if a.pvs_json:
        pvs = json.loads(Path(a.pvs_json).read_text())
        if NULL_KEY not in pvs and not a.no_sts and any(gets_null_cde(r) for r in rows):
            print("Fetching NullCDE values from STS ...")
            pvs.update(fetch_pvs([dict(NULL_CDE, property="(NullCDE)")]))
    elif a.no_sts:
        pvs = {}
    else:
        print("Fetching permissible values from STS ...")
        pvs = fetch_pvs(rows)
    (out / "pvs.json").write_text(json.dumps(pvs, indent=1, sort_keys=True))

    report, gaps, cypher = [], [], []
    for r in sorted(rows, key=lambda x: x["property"]):
        key = f"{r['origin']}:{r['code']}:{r['version']}"
        if r["origin"] == "literal" and key not in pvs:
            pvs[key] = {"status": "ok", "values": sorted(set(r["literal"]))}
        info = pvs.get(key)
        pv_count = (info or {}).get("count", len((info or {}).get("values", [])))
        if info is not None and info.get("status") == "ok" and gets_null_cde(r):
            nulls = pvs.get(NULL_KEY) or {}
            if nulls.get("status") == "ok" and nulls.get("values"):
                info = dict(info, values=sorted(set(info["values"]) | set(nulls["values"])),
                            status="ok", note="+ NullCDE")
                pv_count += len(set(nulls["values"]) - set((pvs[key] or {}).get("values", [])))
            else:
                info = dict(info, note="NullCDE values unavailable: null values may show as gaps")
        v, missing, case_only = verdict(r, observed, info)
        obs = {k: o for k, o in (observed.get(r["property"]) or {}).items() if k != "<null>"}
        report.append({
            **{k: r[k] for k in ("property", "before", "origin", "code", "version", "type_change",
                                 "useNullCDE")},
            "verdict": v,
            "distinct_values": len(obs),
            "records_with_value": sum(o["n"] for o in obs.values()),
            "studies": ",".join(sorted({s for o in obs.values() for s in o["studies"]})),
            "pv_status": " ".join(x for x in ((info or {}).get("status", "not fetched"),
                                              (info or {}).get("note", "")) if x),
            "pv_count": pv_count,
            "missing_values": " | ".join(missing),
        })
        for m in missing:
            gaps.append({"property": r["property"], "value": m, "records": obs[m]["n"],
                         "studies": ",".join(obs[m]["studies"]),
                         "case_only": m in case_only})
        if v == "NOT_IN_API":
            cypher.append(CYPHER.format(prop=r["property"]))

    with open(out / "coverage.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=REPORT_FIELDS)
        w.writeheader()
        w.writerows(report)
    with open(out / "gaps.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["property", "value", "records", "studies", "case_only"])
        w.writeheader()
        w.writerows(gaps)
    # Version recommendation
    base = a.base_version
    nnp: set = set()
    if a.old_model and a.new_model:
        om, nm = load_yaml(a.old_model), load_yaml(a.new_model)
        added_nodes = set(nm.get("Nodes", {})) - set(om.get("Nodes", {}))
        on_new = {p for x in added_nodes for p in (nm["Nodes"][x].get("Props") or [])}
        on_old = {p for x, d in nm.get("Nodes", {}).items() if x not in added_nodes for p in (d.get("Props") or [])}
        nnp = on_new - on_old
    changes = classify_props(old_props, new_props, nnp)
    if a.old_model and a.new_model:
        nm["_props"] = new_props.get("PropDefinitions", new_props)
        changes += classify_model(om, nm)
        base = base or str(om.get("Version", "0.0.0"))
    base = (base or "0.0.0").lstrip("v")
    resolve(changes, {r["property"]: r for r in report}, observed)
    rec = recommend(changes, base)
    for c in changes:
        if c.get("pending") and c["scope"] == "property":
            p = c["item"].split(".")[-1]
            if p not in {r["property"] for r in report if r["verdict"] == "NOT_IN_API"} and p not in api_visible():
                cypher.append(CYPHER.format(prop=p))
    with open(out / "changes.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["scope", "item", "level", "effective", "rule", "evidence"])
        w.writeheader()
        for c in changes:
            w.writerow({k: c.get(k, "") for k in w.fieldnames})
    (out / "not_in_api.cypher").write_text("\n".join(cypher))

    counts = defaultdict(int)
    for r in report:
        counts[r["verdict"]] += 1
    by = defaultdict(lambda: defaultdict(int))
    for c in changes:
        by[c["effective"]][c["rule"].split(" (")[0].split(":")[0]] += 1
    vr = ["## Version recommendation", ""]
    if rec.get("now"):
        vr += [f"* Last release: **{rec['base']}**",
               f"* **Recommended now: {rec['now_version']}** ({rec['now']}), with pending checks treated as unresolved",
               f"* Best case if every pending check passes: {rec['best_version']} ({rec['best']})",
               f"* Changes classified: {len(changes)} ({', '.join(f'{k} {sum(by[k].values())}' for k in ('MAJOR', 'MINOR', 'PATCH') if by[k])})", ""]
        if rec["hard_major"]:
            vr += ["MAJOR regardless of pending checks (data exists, so no escape hatch):", ""]
            vr += [f"* `{c['item']}`: {c['rule']}. {c['evidence']}" for c in rec["hard_major"][:25]]
            vr += [""]
        if rec["pending"]:
            vr += [f"Pending evidence ({len(rec['pending'])} changes): run not_in_api.cypher in Memgraph, save the results with --graph-json, and re-run. See changes.csv.", ""]
        vr += ["version-history.md: list each MAJOR item above under the Breaking Changes heading (Contribution SOP, Section 5, step 2).", ""]
    md = ["# CTDC Enum coverage check", "", *vr,
          f"* Converted properties: {len(report)}",
          *[f"* {k}: {counts[k]}" for k in sorted(counts)],
          "* Observed values come from the public GraphQL API (CTDC metadata is open access).",
          "", "## Verdict key", "",
          "* *NO_DATA*: the API shows no value for this property in any study: escape hatch 1 candidate. "
          "Confirm with the Cypher count, since the API is a projection of the graph.",
          "* *FULL_COVERAGE*: every observed value is in the new list.",
          "* *CASE_ONLY_GAPS*: values differ from the list only by letter case. Still a validation failure.",
          "* *GAPS*: observed values not in the new list (see gaps.csv).",
          "* *PVS_UNAVAILABLE*: data exists but the list could not be read (see pv_status).",
          "* *NOT_IN_API*: the API does not expose this property: run not_in_api.cypher in Memgraph.",
          "", "## Results", "",
          "| Property | Before | New source | Verdict | Values | Records | Studies | Missing |",
          "|---|---|---|---|---|---|---|---|"]
    if not report:
        md[-2:] = ["No property moves to a value list in this change, so there is nothing to check for "
                   "coverage. The version recommendation above still covers every other change."]
    for r in report:
        md.append(f"| `{r['property']}` | {r['before']} | {r['origin']} {r['code']} v{r['version']} | "
                  f"{r['verdict']} | {r['distinct_values']} | {r['records_with_value']} | {r['studies']} | "
                  f"{r['missing_values'][:200]} |")
    if api_errors:
        md += ["", "## API errors", ""] + [f"* {e}" for e in api_errors]
    (out / "coverage.md").write_text("\n".join(md) + "\n")

    print("\n".join(md[:12]))
    print(f"\nWrote {out.resolve()}")


if __name__ == "__main__":
    main()
