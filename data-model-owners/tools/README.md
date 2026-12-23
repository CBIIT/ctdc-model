# Data model owner tools

| Tool | Use it to | Needs |
|---|---|---|
| [`ctdc_enum_coverage.py`](#ctdc_enum_coveragepy-coverage-check-and-version-recommendation) | Check that data already loaded fits a new value list, and get the version bump | Python, NIH VPN (for STS) |
| [`graph_counts.py`](#graph_countspy-memgraph-counts-for-the-coverage-check) | Count values in Memgraph for the properties the coverage check cannot see | Python, Memgraph access |
| [`sts-postman/`](#sts-postman-sts-v2-postman-collection) | Look up models, properties, CDE values, and EDPs in STS by hand | Postman, NIH VPN |

All three only read. None of them changes the model, the data, or STS.

## `ctdc_enum_coverage.py`: coverage check and version recommendation

Run this on any model change that moves a property to a value list (`Type:` to `Enum:`, a swapped `Enum:` reference, a later caDSR CDE version). It produces the evidence the [Versioning Rulebook](../versioning-rulebook.md) asks for in the pull request, and recommends the version bump.

It answers two questions per property:

1. **Does CTDC hold any data for it?** If not, escape hatch 1 applies (Rulebook Section 6).
2. **If it does, is every value in the data inside the new list?** If so, escape hatch 2 applies (the Section 4.4 coverage check). If not, escape hatch 3 applies when every study holding the values is closed: the `studies` column in `coverage.csv` names them.

It then classifies every change between the last release tag and the branch against the Rulebook, applies the escape hatches the evidence supports, and recommends the next version.

A `Type: string` property converted to an `Enum:` that names the same caDSR CDE and version as its `Term:` is classed MINOR with no check needed: the Portal already validated it against that CDE (Rulebook Section 1.1), so no accepted value changes. From `Type: integer` or `number`, the `Type` change is still classed MAJOR, subject to escape hatch 1.

### Where the data comes from

| Input | Source | Notes |
|---|---|---|
| Values in the data | Public CTDC GraphQL API: the resolvers behind the study page Clinical Data tab (`clinicalData`, `clinicalTrialData`) and the Explore tables (`participantOverview`, `biospecimenOverview`, `fileOverview`) | Metadata is open access, so no token is needed. The API exposes only some properties; the rest are reported as `NOT_IN_API` |
| Permissible values | STS v2: `/terms/cde-pvs/{code}/{version}/pvs` for caDSR CDEs and `/edp/{origin}/{id}/{version}/terms` for CRDC EDPs | STS is reachable only on the NIH VPN |
| Null values | The caDSR NullCDE (16476366 v1), from the same STS route | Added to the allowed list for any property whose caDSR `Term:` sets `useNullCDE: Yes`, because MDB adds them when STS and the Data Hub serve the property. Not added for EDP-backed properties: an EDP must include its null values itself |
| Properties the API cannot see | Memgraph, through the Cypher the script writes to `not_in_api.cypher` | Feed the results back with `--graph-json` |

The script only reads: it sends GraphQL queries and HTTP GETs, and changes nothing.

### Run it

On the NIH VPN, with Python 3.10 or later:

```bash
python3 -m pip install requests pyyaml
R=https://raw.githubusercontent.com/CBIIT/ctdc-model
LAST=4.8.0          # the last release tag, not develop (Rulebook Section 3)
BRANCH=CTDC-1234    # the branch under review
python3 data-model-owners/tools/ctdc_enum_coverage.py \
  --old       $R/$LAST/model-desc/ctdc_model_properties_file.yaml \
  --new       $R/$BRANCH/model-desc/ctdc_model_properties_file.yaml \
  --old-model $R/$LAST/model-desc/ctdc_model_file.yaml \
  --new-model $R/$BRANCH/model-desc/ctdc_model_file.yaml \
  --out ./coverage-$BRANCH
```

Local paths work in place of URLs.

### Outputs

| File | What it holds |
|---|---|
| `coverage.md` | The version recommendation, then one row per converted property. Paste it in the pull request |
| `changes.csv` | Every change classified against the Rulebook, with the rule, the effective level, and the evidence |
| `gaps.csv` | Every value in the data that is missing from its new list, with record counts and whether it differs only by letter case |
| `not_in_api.cypher` | The Rulebook query for each property the API cannot see |
| `observed.json`, `pvs.json` | Raw inputs, for re-runs |

### Results per property

| Result | Meaning |
|---|---|
| `NO_DATA` | No value for the property in any study. Escape hatch 1 candidate: confirm with the Cypher count, since the API is a partial view of the graph |
| `FULL_COVERAGE` | Every value in the data is in the new list |
| `CASE_ONLY_GAPS` | Values differ from the list only by letter case. Matching is exact, so they still fail validation |
| `GAPS` | Some values are not in the new list (see `gaps.csv`) |
| `PVS_UNAVAILABLE` | The property holds data but its list could not be read (see the `pv_status` column) |
| `NOT_IN_API` | The API does not expose the property: run `not_in_api.cypher` |

### The version recommendation

* **Recommended now** treats every unresolved item as MAJOR.
* **Best case** is the version if every pending check passes.
* When the two agree, the pending checks cannot change the answer.

To resolve pending items, count the values in Memgraph with [`graph_counts.py`](#graph_countspy-memgraph-counts-for-the-coverage-check), then re-run with `--graph-json graph.json`. (By hand: run `not_in_api.cypher` and save the results as `{"property": {"value": count}}`, with `{}` for a property that has no records.)

### Known limits

* For a `useNullCDE` property, the list the tool checks against is the CDE's own values plus the NullCDE values, which is what STS and the Data Hub serve. Comparing a raw CDE list with STS will show the 14 extra null values; that is expected. If the NullCDE values cannot be fetched, `pv_status` says so and null values may show as gaps.
* Node renames and relationship changes are marked pending until someone counts the node's records.
* A `Term:` change is classified MINOR. If it redefines the property (a different concept, unit, or scale), round it up to MAJOR by hand (Rulebook Section 4.4).

## `graph_counts.py`: Memgraph counts for the coverage check

The coverage check reads values from the public CTDC GraphQL API, which exposes only some properties. For the rest it marks the property `NOT_IN_API` and writes `not_in_api.cypher`: two queries per property. With 30 or more properties that is a lot of queries to run and transcribe by hand. This helper makes it two steps.

### Run it

```bash
# 1. One query for every property in not_in_api.cypher
python3 data-model-owners/tools/graph_counts.py cypher coverage-$BRANCH/not_in_api.cypher > combined.cypher

# 2. Someone with Memgraph access runs combined.cypher in Memgraph Lab
#    and exports the result as JSON or CSV (columns: prop, value, records)

# 3. Convert the export
python3 data-model-owners/tools/graph_counts.py json results.json \
  --props coverage-$BRANCH/not_in_api.cypher > graph.json

# 4. Re-run the coverage check with --graph-json graph.json
```

### What it gets right that a hand-built file can miss

* **Every property is written.** A property with no rows in Memgraph is written as `{}`, which the coverage check reads as "no data" (escape hatch 1). A property left out of the file stays pending.
* **List properties are split.** Values such as `study_age_group` are stored as lists. Each item is counted on its own, so `['Pediatric', 'Adult']` counts once for each value instead of as one string that never matches the value list.
* **Values, not permissible values.** The file holds the values actually stored in the graph. The coverage check compares them to the list itself.

Step 1 also accepts a plain text file with one property name per line.

## `sts-postman/`: STS v2 Postman collection

A Postman collection with one request for every read route in STS v2 (24 requests in 8 folders: models, model, terms, edps, edp, tags, tag, id), and environments for Prod (`https://sts.cancer.gov/v2`) and Local (`http://localhost:8000/v2`). STS is reachable only on the NIH VPN.

### Use it

1. In Postman, **Import** the three files in `sts-postman/`.
2. Pick the **STS Prod** environment.
3. Set the collection variables to what you want to look up. The defaults are CTDC examples:

| Variable | Default | Used by |
|---|---|---|
| `modelHandle`, `versionString` | `CTDC`, `4.10.0` | Model, node, property, and model PV routes |
| `nodeHandle`, `propHandle` | `diagnosis`, `ctep_disease_term` | Node and property routes |
| `cdeId`, `cdeVersion`, `useNullCde` | `16476366`, `1`, `false` | `terms/cde-pvs`: a caDSR CDE's permissible values |
| `edpOrigin`, `edpId`, `edpVersion` | `CRDC`, `CRDC0010`, `2` | `edp` and `edps`: an EDP's terms and the properties that use it |
| `termValue` | `AIDS-related Kaposi sarcoma` | Look up one value of a property |
| `nanoid` | `0wNzGF` (the `diagnosis` node in CTDC 4.10.0) | `id`: any MDB entity by its nanoid, which every response includes |
| `tagKey`, `tagValue` | `Category`, `clinical` | Tag routes |
| `skip`, `limit` | `0`, `20` | Paging, off by default; turn the query parameters on to page |

The most used requests: **Get PVs for a given CDE id and version** (what a CDE allows), **Get PV terms for a given EDP origin, id and version** (what an EDP allows), and **Get the terms (acceptable values) for specified property** (what STS serves for a model property, which is what the Submission Portal validates against).

### Rebuild it

The collection is generated from the STS source, so it can be rebuilt when STS changes:

```bash
git clone --depth 1 https://github.com/CBIIT/bento-sts-monorepo
python3 data-model-owners/tools/sts_postman.py bento-sts-monorepo/backend/src/bento_sts \
  --out data-model-owners/tools/sts-postman
```

It reads the route definitions without running the service. This version was built from `bento-sts-monorepo` at `390e963` (STS 2.5.0); the admin cache-clear route is left out. Every request returned 200 from Prod STS with the default variables on 2026-12-18.
