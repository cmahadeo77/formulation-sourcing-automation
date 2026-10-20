# Roadmap - formulation-sourcing-automation

_Last updated: 2026-10-20_

## M1 - Reproducibility

- [ ] Commit `spec_template.md` and sample `coa_sourcing.json`
- [ ] Add 2-3 anonymized sample COAs as test fixtures
- [ ] Add pytest coverage for `coa_validator.py`

## M2 - Real-world validation

- [ ] Run parser against real Arikina COAs (Ginger CO2, Lemongrass, Noni)
- [ ] Track parse accuracy per field

## M3 - Integration

- [ ] Hand PASS results to `stablecoin-b2b-sourcing` escrow release
- [ ] Expose as a module in `Arikina-Agentic`
