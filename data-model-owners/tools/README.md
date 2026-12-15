# Data model owner tools

## `ctdc_enum_coverage.py`: coverage check and version recommendation

Run this on any model change that moves a property to a value list (`Type:` to `Enum:`, a swapped `Enum:` reference, a later caDSR CDE version). It produces the evidence the [Versioning Rulebook](../versioning-rulebook.md) asks for in the pull request, and recommends the version bump.

It answers two questions per property:

1. **Does CTDC hold any data for it?** If not, escape hatch 1 applies (Rulebook Section 6).
2. **If it does, is every value in the data inside the new list?** If so, escape hatch 2 applies (the Section 4.4 coverage check).

It then classifies every change between the last release tag and the branch against the Rulebook, applies the escape hatches the evidence supports, and recommends the next version.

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

To resolve pending items, have someone with Memgraph access run `not_in_api.cypher` and save the results as `{"property": {"value": count}}`, with `{}` for a property that has no records. Then re-run with `--graph-json results.json`.

### Known limits

* For a `useNullCDE` property, the list the tool checks against is the CDE's own values plus the NullCDE values, which is what STS and the Data Hub serve. Comparing a raw CDE list with STS will show the 14 extra null values; that is expected. If the NullCDE values cannot be fetched, `pv_status` says so and null values may show as gaps.
* Node renames and relationship changes are marked pending until someone counts the node's records.
* A `Term:` change is classified MINOR. If it redefines the property (a different concept, unit, or scale), round it up to MAJOR by hand (Rulebook Section 4.4).
