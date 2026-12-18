#!/usr/bin/env python3
"""Count property values in Memgraph for ctdc_enum_coverage.py.

The coverage check reads values from the public CTDC GraphQL API, which exposes only
some properties. For the rest it writes not_in_api.cypher, one pair of queries per
property. This helper turns that file into a single query, and turns the query's
export into the graph.json that ctdc_enum_coverage.py --graph-json reads.

  # 1. One query for every property in not_in_api.cypher
  python3 graph_counts.py cypher coverage-CTDC-1234/not_in_api.cypher > combined.cypher

  # 2. Run combined.cypher in Memgraph Lab; export the result as JSON or CSV

  # 3. Convert the export; every property is written, {} when it has no data
  python3 graph_counts.py json results.json --props coverage-CTDC-1234/not_in_api.cypher > graph.json

  # 4. Re-run the coverage check with --graph-json graph.json

List values (for example study_age_group) are counted item by item, so a stored list
such as ['Pediatric', 'Adult'] counts once for each value. Read only: it reads files
and prints text.
"""
import argparse, ast, csv, json, re, sys
from collections import Counter
from pathlib import Path

QUERY = "MATCH (n) WHERE n.{p} IS NOT NULL RETURN '{p}' AS prop, n.{p} AS value, count(*) AS records"


def props_from(path):
    """Property names from not_in_api.cypher (its '// prop:' lines) or a plain list, one per line."""
    text = Path(path).read_text(encoding="utf-8")
    found = re.findall(r"^//\s*([A-Za-z_][A-Za-z0-9_]*):", text, re.M)
    if not found:
        found = [l.strip() for l in text.splitlines() if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", l.strip())]
    return list(dict.fromkeys(found))


def items(v):
    if isinstance(v, str) and v.strip().startswith("["):
        for parse in (json.loads, ast.literal_eval):
            try:
                v = parse(v)
                break
            except Exception:
                pass
    return v if isinstance(v, list) else [v]


def read_rows(path):
    if path.endswith(".csv"):
        return list(csv.DictReader(open(path, newline="", encoding="utf-8")))
    data = json.load(open(path, encoding="utf-8"))
    return data if isinstance(data, list) else data.get("results", data.get("rows", []))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cypher", help="write one query for every property")
    c.add_argument("props", help="not_in_api.cypher, or a file with one property per line")
    j = sub.add_parser("json", help="convert a Memgraph Lab export to graph.json")
    j.add_argument("export", help="Memgraph Lab export of the combined query (.json or .csv)")
    j.add_argument("--props", required=True, help="the same file given to the cypher step")
    a = ap.parse_args()
    if a.cmd == "cypher":
        props = props_from(a.props)
        if not props:
            sys.exit(f"No property names found in {a.props}")
        print("\nUNION ALL\n".join(QUERY.format(p=p) for p in props) + ";")
        print(f"{len(props)} properties", file=sys.stderr)
        return
    props = props_from(a.props)
    out = {p: Counter() for p in props}
    for r in read_rows(a.export):
        p, n = r["prop"], int(float(r["records"]))
        for v in items(r["value"]):
            if v is not None and v != "":
                out.setdefault(p, Counter())[str(v)] += n
    json.dump({p: dict(c) for p, c in sorted(out.items())}, sys.stdout, indent=1)
    print()
    print(f"{sum(1 for c in out.values() if c)} of {len(out)} properties have data", file=sys.stderr)


if __name__ == "__main__":
    main()
