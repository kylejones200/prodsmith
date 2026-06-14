# ProdSmith

**Production QA and workflow readiness scoring.**

Production history is the bridge between subsurface data and Aries economics.
If monthly volumes are duplicated, phases are swapped, or rates are 12x above
local analogs, every forecast and reserves case built on that history inherits
the error silently.

ProdSmith scores a well's monthly production history for decision readiness:
a 0-100 score, workflow-specific readiness percentages, flags explaining *why*,
and a recommendation for what to fix before forecasting or economics.

```
$ prodcheck check data/examples/phase_swap.json

phase_swap.json: API=42-003-88201, basin=permian_delaware
Score: 82 / 100  [High]

Flags:
  [severe  ] Gas and oil appear swapped for 6 months (2020-01 through 2020-06).

Workflow readiness:
  basic_production_viewing  100%  (ready)
  type_curve_fitting          40%  (not ready)
  decline_forecasting         65%  (not ready)
  aries_economics              45%  (not ready)
  analog_analytics           100%  (ready)

Recommendation:
  This well is not ready for type-curve fitting.
```

## Install

Requires Python >= 3.10.

```bash
cd prodsmith
uv sync --extra dev      # or: pip install -e ".[dev]"
```

## Usage

```bash
# Score a single production history
prodcheck check path/to/history.json

# Run ProdSmith on the bundled example histories
prodcheck demo
```

### Production history JSON format

```json
{
  "api_number": "42-003-45678",
  "basin": "permian_delaware",
  "completion_date": "2019-06-15",
  "first_production_date": "2019-08-01",
  "lateral_length_ft": 10200,
  "vintage_year": 2019,
  "records": [
    {
      "production_date": "2019-08",
      "oil_bbl": 14200,
      "gas_mcf": 21300,
      "water_bbl": 8200,
      "days_on": 31,
      "reporting_source": "operator"
    }
  ]
}
```

All fields except `api_number` and `records` are optional — checks that need a
field they don't have simply don't fire.

## The checks

| Rule | What it catches |
| --- | --- |
| `negative_volume` | Negative oil, gas, or water volumes in a monthly record. |
| `duplicate_month` | The same production month appears more than once. |
| `missing_months` | Gaps in the monthly production sequence. |
| `first_prod_before_completion` | First production precedes the completion date. |
| `impossible_rate` | Daily rate exceeds basin physical ceiling. |
| `analog_outlier` | Peak rate is far above nearby wells with similar completion vintage. |
| `phase_swap` | Gas and oil appear swapped for multiple consecutive months. |
| `reporting_source_change` | Abrupt rate change at a reporting source boundary. |
| `allocation_artifact` | Nearly flat volumes suggesting allocated rather than measured data. |
| `shut_in_recovery` | Rate spike after a shut-in period. |

Each rule produces a `Flag` with severity, penalty, and affected workflows.
The score starts at 100 and subtracts each penalty.

## Workflow readiness

ProdSmith reports readiness for five downstream workflows:

- **basic_production_viewing** — safe for charts and tabular review
- **type_curve_fitting** — enough clean history for analog or type-curve assignment
- **decline_forecasting** — suitable for Arps or ML decline models
- **aries_economics** — trustworthy enough to feed an Aries case
- **analog_analytics** — comparable to offset wells in the same basin/vintage

That last sentence — *"This well is not ready for type-curve fitting"* — is the product.

## Project layout

```
src/prodsmith/
  config.py   - paths, thresholds
  history.py  - MonthlyRecord / ProductionHistory data model
  priors.py   - basin production norms
  rules.py    - per-history checks (Flag objects)
  score.py    - combines flags into Report + workflow readiness
  cli.py      - `prodcheck` entry point
data/
  priors.json     - basin analog norms
  examples/       - example production histories, one per flag type
tests/            - pytest unit tests
```

## Development

```bash
uv run pytest          # run tests
uv run ruff check .     # lint
```

## License

MIT — see [LICENSE](LICENSE).
