# Formulation & Supply Chain Automation
### Personal Care Products — AI-Powered Formulation + COA-Gated Ingredient Sourcing

> Build a formula. Define the spec. Source only suppliers who pass it. Automate the PO.

---

## The Problem

Personal care brands navigate a fragmented, manual process across formulation and sourcing:

- Formulators build INCI lists in spreadsheets with no direct link to sourcing
- COA validation is done manually — PDF by PDF — before each ingredient order
- Suppliers who fail spec still get POs because there's no automated gate
- No traceability between the product formula and the actual batch ingredients received

This repo automates that entire chain — from product brief to validated, spec-compliant ingredient sourcing.

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│  PRODUCT BRIEF                                                  │
│  "Natural moisturizer, dry skin, clean label, EU compliant"    │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  FORMULATION ENGINE  (Claude API)                               │
│  → INCI ingredient list                                         │
│  → Usage % ranges (min/max)                                     │
│  → Function per ingredient (emollient, humectant, preservative) │
│  → Regulatory flags (EU Annex, REACH, California Prop 65)      │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  SPEC BUILDER                                                   │
│  Per ingredient:                                                │
│  → Purity % minimum                                             │
│  → pH range                                                     │
│  → Microbial limits (TPC, Yeast/Mold, Staph, E. coli)         │
│  → Heavy metals (Pb, As, Cd, Hg ppm limits)                   │
│  → Certifications required (Organic, Fair Trade, Cosmos, etc.) │
└────────────────────────────┬────────────────────────────────────┘
                             │
                             ▼
┌─────────────────────────────────────────────────────────────────┐
│  COA PARSER + VALIDATOR                                         │
│  → Extract values from supplier COA (PDF or structured data)   │
│  → Compare against spec — PASS / FAIL / DEVIATION              │
│  → Flag out-of-spec parameters with delta                       │
└────────────────────────────┬────────────────────────────────────┘
                             │
                      ┌──────┴──────┐
                      │             │
                    PASS          FAIL
                      │             │
                      ▼             ▼
         ┌─────────────────┐   ┌──────────────────┐
         │ SOURCING TRIGGER│   │ REJECTION REPORT  │
         │ Auto RFQ / PO   │   │ Sent to supplier  │
         │ Stablecoin escrow│  │ with deviation    │
         │ payment queued  │   │ details           │
         └─────────────────┘   └──────────────────┘
```

---

## Key Features

### Formulation Engine
- AI-generated INCI formulations from a plain-language product brief
- Usage % recommendations based on industry standards and regulatory limits
- Automatic regulatory flag — EU Cosmetics Regulation, Prop 65, REACH

### Spec Builder
- Converts INCI formula into per-ingredient specification sheets
- Industry-standard limits for purity, microbial, heavy metals
- Certification requirements (Cosmos Organic, Ecocert, Fair Trade, etc.)
- Exportable as PDF spec sheet for supplier communication

### COA Parser
- Extracts structured data from supplier COA documents (PDF text or structured)
- AI-assisted parsing for non-standard COA formats
- Handles: purity, assay, moisture, pH, specific gravity, microbial, heavy metals, pesticides

### COA Validator
- Automated PASS / FAIL / DEVIATION against spec
- Deviation report with exact delta per parameter
- Batch validation across multiple suppliers simultaneously

### Sourcing Trigger
- Auto-generate RFQ when no current supplier holds validated stock
- Auto-generate PO when COA-validated supplier has inventory
- Direct integration with stablecoin escrow payment on PO approval

### Dashboard
- Formula tracker — active formulas, spec status, batch history
- Supplier COA status board — pass rates by supplier and ingredient
- Sourcing pipeline — RFQ → PO → delivery → payment status

---

## Repository Structure

```
formulation-sourcing-automation/
├── src/
│   ├── formulation_engine.py    # Claude-powered INCI formula generator
│   ├── spec_builder.py          # Formula → per-ingredient spec sheets
│   ├── coa_parser.py            # Extract structured data from COA docs
│   ├── coa_validator.py         # COA vs spec — PASS/FAIL/DEVIATION
│   ├── supplier_matcher.py      # Match validated suppliers to ingredient needs
│   └── sourcing_trigger.py      # Auto RFQ/PO generation on COA pass
├── data/
│   ├── ingredient_db/           # Ingredient reference data (INCI, CAS, limits)
│   ├── formulations/            # Saved formula outputs (JSON)
│   └── coa_samples/             # Example COA documents for testing
├── dashboard/
│   └── app.py                   # Streamlit sourcing + COA status dashboard
├── workflows/
│   └── coa_sourcing.json        # n8n workflow — COA receipt → validation → PO trigger
├── docs/
│   └── spec_template.md         # Ingredient spec sheet template
├── .env.example
├── .gitignore
└── README.md
```

---

## Tech Stack

| Layer | Technology |
|---|---|
| Formulation AI | Claude API (claude-sonnet-4-6) |
| COA Parsing | Claude API + PyMuPDF (PDF extraction) |
| Backend | Python 3.11+ |
| Ingredient Database | JSON / SQLite (upgradeable to Postgres) |
| Dashboard | Streamlit |
| Workflow Automation | n8n |
| Payments | USDC / Circle API (via stablecoin-b2b-sourcing) |

---

## Roadmap

- [x] Formulation engine (Claude-powered)
- [x] Spec builder per ingredient
- [x] COA parser (structured + PDF)
- [x] COA validator with deviation reporting
- [x] Supplier matching
- [x] Sourcing trigger (RFQ/PO)
- [x] Dashboard
- [ ] PDF spec sheet export
- [ ] Supplier portal (submit COA directly)
- [ ] ERP integration (NetSuite, Cin7)
- [ ] Regulatory database updates (EU Annex VI, VII, XI)

---

*Pairs with [stablecoin-b2b-sourcing](https://github.com/cmahadeo77/stablecoin-b2b-sourcing) — COA-validated POs trigger automatic escrow payments.*
