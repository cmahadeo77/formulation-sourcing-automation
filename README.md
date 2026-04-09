# Formulation & Supply Chain Automation
### Personal Care Products — AI-Powered Formulation + COA-Gated Ingredient Sourcing

> Build a formula. Know the market. Define the spec. Source only suppliers who pass it. Automate the PO.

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
│  MARKET SCANNER                                                 │
│  → Live product data from Open Beauty Facts API                 │
│  → Ingredient frequency across market (what's commodity)        │
│  → Google Trends signals (rising / stable / declining)          │
│  → Feeds market context directly into formulation brief         │
└────────────────────────────┬────────────────────────────────────┘
                             │  market context injected
                             ▼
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
│  COMPETITIVE ANALYZER  (Claude API)                             │
│  → Ingredient overlap: how common is your formula vs market?   │
│  → Claim differentiation: what you have that others don't      │
│  → White space: unmet ingredient/claim combinations            │
│  → Trend alignment: are your key actives rising or falling?    │
│  → Positioning recommendations                                  │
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
│  → Extract values from supplier COA (PDF, image, or text)      │
│  → Claude Vision fallback for scanned / non-standard COAs      │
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

### Market Scanner
- Pulls live product data from [Open Beauty Facts](https://world.openbeautyfacts.org/) — real INCI lists from market products
- Tracks ingredient momentum via Google Trends (rising / stable / declining)
- Aggregates top ingredients and claims across a product category
- Output feeds directly into the formulation brief — formulas are market-aware before a single ingredient is chosen

### Competitive Analyzer
- Claude-powered gap analysis comparing your formula vs current market comps
- Ingredient overlap matrix: commodity vs differentiator vs white space
- Claim differentiation: what you have that the market doesn't, and what you're missing
- Trend alignment: are your key actives rising or declining in consumer interest?
- Strategic positioning recommendations and risk flags

### Formulation Engine
- AI-generated INCI formulations from a plain-language product brief
- Market context injected automatically — avoids commodity formulations
- Usage % recommendations based on industry standards and regulatory limits
- Automatic regulatory flag — EU Cosmetics Regulation, Prop 65, REACH

### Spec Builder
- Converts INCI formula into per-ingredient specification sheets
- Industry-standard limits for purity, microbial, heavy metals
- Certification requirements (Cosmos Organic, Ecocert, Fair Trade, etc.)
- Exportable as PDF spec sheet for supplier communication

### COA Parser
- Extracts structured data from supplier COA documents — PDF, image, or plain text
- Claude Vision fallback for scanned or non-standard COA formats
- Handles: purity, assay, moisture, pH, specific gravity, microbial, heavy metals, pesticides, certifications

### COA Validator
- Automated PASS / FAIL / DEVIATION against spec
- Deviation report with exact delta per parameter
- Batch validation across multiple suppliers simultaneously

### Sourcing Trigger
- Auto-generate RFQ when no current supplier holds validated stock
- Auto-generate PO when COA-validated supplier has inventory
- Direct integration with stablecoin escrow payment on PO approval

### Dashboard
- **Market vs R&D panel** — bubble chart of market frequency vs trend score; quadrant view of white space, commodity, trending, and niche ingredients
- Gap tables: rising trends not yet in R&D, white space ingredients, declining ingredients to reconsider
- Formula tracker — active formulas, spec status, batch history
- Supplier COA status board — pass rates by supplier and ingredient
- Sourcing pipeline — RFQ → PO → delivery → payment status

---

## Repository Structure

```
formulation-sourcing-automation/
├── src/
│   ├── market_scanner.py        # Live market data — Open Beauty Facts + Google Trends
│   ├── competitive_analyzer.py  # Claude-powered formula vs market gap analysis
│   ├── formulation_engine.py    # Claude-powered INCI formula generator (market-aware)
│   ├── spec_builder.py          # Formula → per-ingredient spec sheets
│   ├── coa_parser.py            # Extract structured data from COA (PDF, image, text)
│   ├── coa_validator.py         # COA vs spec — PASS/FAIL/DEVIATION
│   └── sourcing_trigger.py      # Auto RFQ/PO generation on COA pass
├── data/
│   ├── market_cache/            # Cached market scans (7-day TTL)
│   ├── ingredient_db/           # Ingredient reference data (INCI, CAS, limits)
│   ├── formulations/            # Saved formula outputs (JSON)
│   └── coa_samples/             # Example COA documents for testing
├── dashboard/
│   └── app.py                   # Streamlit — formulas, COA status, market vs R&D panel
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
| Market Intelligence | Open Beauty Facts API + Google Trends (pytrends) |
| Competitive Analysis | Claude API (claude-sonnet-4-6) |
| Formulation AI | Claude API (claude-sonnet-4-6) |
| COA Parsing | Claude API + PyMuPDF — text + Vision fallback |
| Backend | Python 3.11+ |
| Ingredient Database | JSON / SQLite (upgradeable to Postgres) |
| Dashboard | Streamlit + Plotly |
| Workflow Automation | n8n |
| Payments | USDC / Circle API (via stablecoin-b2b-sourcing) |

---

## Roadmap

- [x] Market scanner — Open Beauty Facts + Google Trends
- [x] Competitive analyzer — formula vs market gap analysis
- [x] Formulation engine (Claude-powered, market-aware)
- [x] Spec builder per ingredient
- [x] COA parser — PDF, image (Claude Vision), and text
- [x] COA validator with deviation reporting
- [x] Sourcing trigger (RFQ/PO)
- [x] Dashboard — Market vs R&D panel, COA board, sourcing pipeline
- [ ] PDF spec sheet export
- [ ] Supplier portal (submit COA directly)
- [ ] ERP integration (NetSuite, Cin7)
- [ ] Regulatory database updates (EU Annex VI, VII, XI)
- [ ] Mintel / WGSN trend feed integration

---

*Pairs with [stablecoin-b2b-sourcing](https://github.com/cmahadeo77/stablecoin-b2b-sourcing) — COA-validated POs trigger automatic escrow payments.*
