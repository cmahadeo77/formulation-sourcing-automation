"""
COA Validator
Compares a supplier's Certificate of Analysis against an ingredient spec sheet.

Returns: PASS | FAIL | DEVIATION with per-parameter detail.

A DEVIATION is a borderline result that requires manual review.
FAIL triggers automatic rejection report generation.
PASS triggers sourcing_trigger.py.
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional
import json

from spec_builder import IngredientSpec


class Result(Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    DEVIATION = "DEVIATION"
    MISSING = "MISSING"       # COA did not include this parameter


@dataclass
class ParameterCheck:
    parameter: str
    spec_limit: str
    coa_value: str
    result: Result
    delta: Optional[str] = None
    note: str = ""


@dataclass
class ValidationReport:
    inci_name: str
    supplier_name: str
    coa_lot_number: str
    overall_result: Result
    checks: list[ParameterCheck] = field(default_factory=list)
    rejection_reasons: list[str] = field(default_factory=list)
    deviation_notes: list[str] = field(default_factory=list)

    def passed(self) -> bool:
        return self.overall_result == Result.PASS

    def to_dict(self) -> dict:
        return {
            "inci_name": self.inci_name,
            "supplier": self.supplier_name,
            "lot": self.coa_lot_number,
            "result": self.overall_result.value,
            "rejections": self.rejection_reasons,
            "deviations": self.deviation_notes,
            "checks": [
                {
                    "parameter": c.parameter,
                    "spec": c.spec_limit,
                    "coa": c.coa_value,
                    "result": c.result.value,
                    "delta": c.delta,
                    "note": c.note,
                }
                for c in self.checks
            ],
        }

    def print_report(self):
        icon = {"PASS": "✅", "FAIL": "❌", "DEVIATION": "⚠️"}
        print(f"\n{'='*65}")
        print(f"{icon.get(self.overall_result.value, '?')} COA VALIDATION: {self.overall_result.value}")
        print(f"  Ingredient: {self.inci_name}")
        print(f"  Supplier:   {self.supplier_name}")
        print(f"  Lot #:      {self.coa_lot_number}")
        print(f"{'='*65}")

        for check in self.checks:
            status_icon = {"PASS": "✓", "FAIL": "✗", "DEVIATION": "△", "MISSING": "?"}
            icon_char = status_icon.get(check.result.value, "?")
            delta_str = f"  (Δ {check.delta})" if check.delta else ""
            print(f"  {icon_char} {check.parameter:<35} spec: {check.spec_limit:<15} coa: {check.coa_value}{delta_str}")
            if check.note:
                print(f"      → {check.note}")

        if self.rejection_reasons:
            print(f"\n  REJECTION REASONS:")
            for r in self.rejection_reasons:
                print(f"    • {r}")

        if self.deviation_notes:
            print(f"\n  DEVIATIONS (review required):")
            for d in self.deviation_notes:
                print(f"    • {d}")
        print()


# ---------------------------------------------------------------------------
# Validator
# ---------------------------------------------------------------------------

class COAValidator:

    # Deviation threshold — within this % of limit triggers DEVIATION not FAIL
    DEVIATION_TOLERANCE = 0.05   # 5% buffer

    def validate(self, spec: IngredientSpec, coa: dict, supplier_name: str = "Unknown") -> ValidationReport:
        """
        Validate a COA against a spec.

        Args:
            spec:          IngredientSpec from spec_builder
            coa:           dict of COA values — keys match parameter names
                           Example: {
                             "purity_pct": 98.5,
                             "ph": 5.2,
                             "moisture_pct": 0.3,
                             "tpc_cfu_g": 50,
                             "yeast_mold_cfu_g": 5,
                             "staph_aureus": "absent",
                             "e_coli": "absent",
                             "lead_ppm": 2.1,
                             "arsenic_ppm": 0.8,
                             "cadmium_ppm": 0.1,
                             "mercury_ppm": 0.05,
                             "certifications": ["Organic", "Cosmos"],
                           }
            supplier_name: Name of the supplier submitting the COA

        Returns:
            ValidationReport
        """
        checks: list[ParameterCheck] = []
        rejections: list[str] = []
        deviations: list[str] = []

        # --- Purity ---
        if spec.purity_min_pct is not None:
            val = coa.get("purity_pct") or coa.get("assay_pct")
            check = self._check_min("Purity / Assay (%)", val, spec.purity_min_pct, higher_is_better=True)
            checks.append(check)
            self._triage(check, rejections, deviations)

        # --- pH ---
        if spec.ph_min is not None or spec.ph_max is not None:
            val = coa.get("ph")
            check = self._check_range("pH", val, spec.ph_min, spec.ph_max)
            checks.append(check)
            self._triage(check, rejections, deviations)

        # --- Moisture ---
        if spec.moisture_max_pct is not None:
            val = coa.get("moisture_pct") or coa.get("water_content_pct")
            check = self._check_max("Moisture Content (%)", val, spec.moisture_max_pct)
            checks.append(check)
            self._triage(check, rejections, deviations)

        # --- Acid Value ---
        if spec.acid_value_max is not None:
            val = coa.get("acid_value")
            check = self._check_max("Acid Value (mg KOH/g)", val, spec.acid_value_max)
            checks.append(check)
            self._triage(check, rejections, deviations)

        # --- Peroxide Value ---
        if spec.peroxide_value_max is not None:
            val = coa.get("peroxide_value")
            check = self._check_max("Peroxide Value (mEq/kg)", val, spec.peroxide_value_max)
            checks.append(check)
            self._triage(check, rejections, deviations)

        # --- Microbial ---
        if spec.microbial_tpc_max is not None:
            val = coa.get("tpc_cfu_g") or coa.get("total_plate_count")
            check = self._check_max("TPC (CFU/g)", val, spec.microbial_tpc_max)
            checks.append(check)
            self._triage(check, rejections, deviations)

        if spec.microbial_yeast_mold_max is not None:
            val = coa.get("yeast_mold_cfu_g") or coa.get("yeast_mold")
            check = self._check_max("Yeast & Mold (CFU/g)", val, spec.microbial_yeast_mold_max)
            checks.append(check)
            self._triage(check, rejections, deviations)

        for pathogen, coa_key, spec_attr in [
            ("Staphylococcus aureus", "staph_aureus", "microbial_staph_absent"),
            ("E. coli", "e_coli", "microbial_ecoli_absent"),
            ("Pseudomonas aeruginosa", "pseudomonas", "microbial_pseudomonas_absent"),
        ]:
            if getattr(spec, spec_attr):
                val = coa.get(coa_key, "")
                check = self._check_absent(pathogen, val)
                checks.append(check)
                self._triage(check, rejections, deviations)

        # --- Heavy metals ---
        for metal, coa_key, spec_attr, label in [
            ("Lead (Pb)", "lead_ppm", "lead_pb_max_ppm", "Lead (Pb) ppm"),
            ("Arsenic (As)", "arsenic_ppm", "arsenic_as_max_ppm", "Arsenic (As) ppm"),
            ("Cadmium (Cd)", "cadmium_ppm", "cadmium_cd_max_ppm", "Cadmium (Cd) ppm"),
            ("Mercury (Hg)", "mercury_ppm", "mercury_hg_max_ppm", "Mercury (Hg) ppm"),
        ]:
            limit = getattr(spec, spec_attr)
            if limit is not None:
                val = coa.get(coa_key)
                check = self._check_max(label, val, limit)
                checks.append(check)
                self._triage(check, rejections, deviations)

        # --- Certifications ---
        for cert in spec.required_certifications:
            coa_certs = [c.lower() for c in coa.get("certifications", [])]
            present = cert.lower() in coa_certs
            check = ParameterCheck(
                parameter=f"Certification: {cert}",
                spec_limit="Required",
                coa_value="Present" if present else "Not listed",
                result=Result.PASS if present else Result.FAIL,
                note="" if present else f"{cert} certification missing from COA",
            )
            checks.append(check)
            self._triage(check, rejections, deviations)

        # --- Overall result ---
        if rejections:
            overall = Result.FAIL
        elif deviations:
            overall = Result.DEVIATION
        else:
            overall = Result.PASS

        return ValidationReport(
            inci_name=spec.inci_name,
            supplier_name=supplier_name,
            coa_lot_number=coa.get("lot_number", "N/A"),
            overall_result=overall,
            checks=checks,
            rejection_reasons=rejections,
            deviation_notes=deviations,
        )

    # -----------------------------------------------------------------------
    # Internal check helpers
    # -----------------------------------------------------------------------

    def _check_min(self, param: str, value, min_val: float, higher_is_better: bool = True) -> ParameterCheck:
        if value is None:
            return ParameterCheck(param, f"≥ {min_val}", "Not reported", Result.MISSING,
                                  note="Parameter missing from COA")
        value = float(value)
        delta = value - min_val
        if delta >= 0:
            return ParameterCheck(param, f"≥ {min_val}", str(value), Result.PASS,
                                  delta=f"+{delta:.2f}")
        within_tolerance = abs(delta) <= min_val * self.DEVIATION_TOLERANCE
        result = Result.DEVIATION if within_tolerance else Result.FAIL
        return ParameterCheck(param, f"≥ {min_val}", str(value), result,
                              delta=f"{delta:.2f}",
                              note=f"Below minimum by {abs(delta):.2f}")

    def _check_max(self, param: str, value, max_val: float) -> ParameterCheck:
        if value is None:
            return ParameterCheck(param, f"≤ {max_val}", "Not reported", Result.MISSING,
                                  note="Parameter missing from COA")
        value = float(value)
        delta = value - max_val
        if delta <= 0:
            return ParameterCheck(param, f"≤ {max_val}", str(value), Result.PASS,
                                  delta=f"{delta:.2f}")
        within_tolerance = delta <= max_val * self.DEVIATION_TOLERANCE
        result = Result.DEVIATION if within_tolerance else Result.FAIL
        return ParameterCheck(param, f"≤ {max_val}", str(value), result,
                              delta=f"+{delta:.2f}",
                              note=f"Exceeds limit by {delta:.2f}")

    def _check_range(self, param: str, value, min_val, max_val) -> ParameterCheck:
        if value is None:
            return ParameterCheck(param, f"{min_val}–{max_val}", "Not reported", Result.MISSING,
                                  note="Parameter missing from COA")
        value = float(value)
        spec_str = f"{min_val}–{max_val}"
        if (min_val is None or value >= min_val) and (max_val is None or value <= max_val):
            return ParameterCheck(param, spec_str, str(value), Result.PASS)
        return ParameterCheck(param, spec_str, str(value), Result.FAIL,
                              note=f"Outside range {spec_str}")

    def _check_absent(self, param: str, value: str) -> ParameterCheck:
        absent = str(value).strip().lower() in ("absent", "not detected", "nd", "<1", "0", "neg", "negative")
        return ParameterCheck(
            param, "Absent", str(value),
            Result.PASS if absent else Result.FAIL,
            note="" if absent else "Pathogen detected — automatic rejection",
        )

    def _triage(self, check: ParameterCheck, rejections: list, deviations: list):
        if check.result == Result.FAIL:
            rejections.append(f"{check.parameter}: {check.coa_value} (spec: {check.spec_limit}){' — ' + check.note if check.note else ''}")
        elif check.result == Result.DEVIATION:
            deviations.append(f"{check.parameter}: {check.coa_value} (spec: {check.spec_limit}, Δ {check.delta})")
        elif check.result == Result.MISSING:
            rejections.append(f"{check.parameter}: not reported on COA")


# ---------------------------------------------------------------------------
# Example
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from spec_builder import IngredientSpec

    # Example spec for Shea Butter
    spec = IngredientSpec(
        inci_name="BUTYROSPERMUM PARKII (SHEA) BUTTER",
        common_name="Shea Butter",
        cas_number="194043-92-0",
        function="emollient",
        usage_pct=5.0,
        purity_min_pct=98.0,
        moisture_max_pct=0.5,
        acid_value_max=5.0,
        peroxide_value_max=5.0,
        microbial_tpc_max=100,
        microbial_yeast_mold_max=10,
        lead_pb_max_ppm=10,
        arsenic_as_max_ppm=3,
        cadmium_cd_max_ppm=1,
        mercury_hg_max_ppm=1,
        required_certifications=["Organic"],
    )

    # Supplier A — COA that passes
    coa_pass = {
        "lot_number": "SB-2026-0441",
        "purity_pct": 99.2,
        "moisture_pct": 0.3,
        "acid_value": 3.1,
        "peroxide_value": 2.8,
        "tpc_cfu_g": 40,
        "yeast_mold_cfu_g": 5,
        "staph_aureus": "absent",
        "e_coli": "absent",
        "pseudomonas": "absent",
        "lead_ppm": 1.2,
        "arsenic_ppm": 0.5,
        "cadmium_ppm": 0.1,
        "mercury_ppm": 0.02,
        "certifications": ["Organic", "Fair Trade"],
    }

    # Supplier B — COA that fails
    coa_fail = {
        "lot_number": "SB-2026-0099",
        "purity_pct": 94.0,     # below 98% spec
        "moisture_pct": 0.8,     # exceeds 0.5% limit
        "acid_value": 7.2,       # exceeds 5.0 limit
        "peroxide_value": 3.1,
        "tpc_cfu_g": 850,        # exceeds 100 limit
        "yeast_mold_cfu_g": 5,
        "staph_aureus": "absent",
        "e_coli": "absent",
        "pseudomonas": "absent",
        "lead_ppm": 1.5,
        "arsenic_ppm": 0.6,
        "cadmium_ppm": 0.2,
        "mercury_ppm": 0.03,
        "certifications": [],    # missing Organic cert
    }

    validator = COAValidator()

    print("\n--- Supplier A (Nkemdirim Naturals) ---")
    report_a = validator.validate(spec, coa_pass, supplier_name="Nkemdirim Naturals Cooperative")
    report_a.print_report()

    print("\n--- Supplier B (Unknown) ---")
    report_b = validator.validate(spec, coa_fail, supplier_name="Unknown Supplier Ltd")
    report_b.print_report()
