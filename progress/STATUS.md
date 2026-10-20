# Status - formulation-sourcing-automation

_Last reviewed: 2026-10-20_

AI formulation engine plus COA-gated ingredient sourcing for personal care: market scan -> formula -> competitive analysis -> spec -> COA validation -> sourcing trigger.

## Components

| Component | State | Notes |
|---|---|---|
| market_scanner.py | Built | Open Beauty Facts + Google Trends signals |
| formulation_engine.py | Built | Claude INCI list, usage ranges, regulatory flags |
| competitive_analyzer.py | Built | Overlap, white space, positioning |
| spec_builder.py | Built | Ingredient spec generation |
| coa_parser.py / coa_validator.py | Built | PDF + Claude Vision extraction, PASS/FAIL |
| sourcing_trigger.py | Built | PO trigger on PASS |
| dashboard/app.py | Built | UI |
| Tests / sample data | Missing | README references `coa_sourcing.json` and `spec_template.md` not in repo |

## Known gaps

- README references `coa_sourcing.json` and `spec_template.md` which are not committed.
- No sample COA fixtures or tests.

## Next up

See **M1 - Reproducibility** in [ROADMAP.md](ROADMAP.md).
