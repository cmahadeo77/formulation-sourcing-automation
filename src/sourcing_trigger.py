"""
Sourcing Trigger
Runs after COA validation. On PASS → generates PO and queues stablecoin payment.
On FAIL → generates rejection report for supplier.
On DEVIATION → routes to manual review queue.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
import json
import os
import uuid

from coa_validator import ValidationReport, Result


@dataclass
class PurchaseOrder:
    po_number: str
    inci_name: str
    supplier_name: str
    supplier_wallet: str
    quantity_kg: float
    unit_price_usd: float
    lot_number: str
    coa_validated: bool
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    payment_status: str = "pending_escrow"
    notes: str = ""

    @property
    def total_usdc(self) -> float:
        return round(self.quantity_kg * self.unit_price_usd, 2)

    def to_dict(self):
        return {**self.__dict__, "total_usdc": self.total_usdc}


@dataclass
class RejectionReport:
    supplier_name: str
    inci_name: str
    lot_number: str
    rejection_reasons: list[str]
    deviation_notes: list[str]
    generated_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())

    def email_body(self) -> str:
        lines = [
            f"Dear {self.supplier_name},",
            "",
            f"Thank you for submitting your Certificate of Analysis for {self.inci_name} (Lot: {self.lot_number}).",
            "",
            "After automated review against our ingredient specifications, we are unable to approve",
            "this lot for use. The following parameters did not meet our requirements:",
            "",
        ]
        for reason in self.rejection_reasons:
            lines.append(f"  • {reason}")

        if self.deviation_notes:
            lines += [
                "",
                "The following parameters were borderline and require additional documentation:",
                "",
            ]
            for note in self.deviation_notes:
                lines.append(f"  • {note}")

        lines += [
            "",
            "Please review your quality control process and resubmit a COA for a compliant lot.",
            "Our full ingredient specification sheet is available on request.",
            "",
            "Best regards,",
            "Quality & Sourcing Team",
        ]
        return "\n".join(lines)


class SourcingTrigger:

    def __init__(
        self,
        output_dir: str = "data/sourcing",
        stablecoin_integration: bool = False,
    ):
        self.output_dir = output_dir
        self.stablecoin_integration = stablecoin_integration
        os.makedirs(output_dir, exist_ok=True)

    def process(
        self,
        report: ValidationReport,
        quantity_kg: float,
        unit_price_usd: float,
        supplier_wallet: str = "",
    ) -> dict:
        """
        Process a COA validation report and take the appropriate action.

        Returns a dict with action taken and any generated documents.
        """
        if report.overall_result == Result.PASS:
            return self._handle_pass(report, quantity_kg, unit_price_usd, supplier_wallet)
        elif report.overall_result == Result.FAIL:
            return self._handle_fail(report)
        elif report.overall_result == Result.DEVIATION:
            return self._handle_deviation(report, quantity_kg, unit_price_usd)
        else:
            return {"action": "unknown", "result": report.overall_result.value}

    def _handle_pass(self, report: ValidationReport, qty: float, price: float, wallet: str) -> dict:
        po_number = f"PO-{datetime.utcnow().strftime('%Y%m%d')}-{str(uuid.uuid4())[:6].upper()}"

        po = PurchaseOrder(
            po_number=po_number,
            inci_name=report.inci_name,
            supplier_name=report.supplier_name,
            supplier_wallet=wallet or "WALLET_PENDING",
            quantity_kg=qty,
            unit_price_usd=price,
            lot_number=report.coa_lot_number,
            coa_validated=True,
            notes=f"COA auto-validated. All {len(report.checks)} parameters passed.",
        )

        # Save PO
        po_path = f"{self.output_dir}/{po_number}.json"
        with open(po_path, "w") as f:
            json.dump(po.to_dict(), f, indent=2)

        print(f"\n✅ COA PASSED — PO GENERATED")
        print(f"   PO Number:   {po.po_number}")
        print(f"   Ingredient:  {po.inci_name}")
        print(f"   Supplier:    {po.supplier_name}")
        print(f"   Lot:         {po.lot_number}")
        print(f"   Quantity:    {po.quantity_kg} kg @ ${po.unit_price_usd}/kg")
        print(f"   Total USDC:  ${po.total_usdc}")
        print(f"   Payment:     Stablecoin escrow queued")

        if self.stablecoin_integration:
            self._queue_escrow_payment(po)

        return {
            "action": "po_generated",
            "po_number": po.po_number,
            "total_usdc": po.total_usdc,
            "po_path": po_path,
        }

    def _handle_fail(self, report: ValidationReport) -> dict:
        rejection = RejectionReport(
            supplier_name=report.supplier_name,
            inci_name=report.inci_name,
            lot_number=report.coa_lot_number,
            rejection_reasons=report.rejection_reasons,
            deviation_notes=report.deviation_notes,
        )

        # Save rejection report
        safe = report.supplier_name.lower().replace(" ", "_")
        path = f"{self.output_dir}/rejection_{safe}_{report.coa_lot_number}.txt"
        with open(path, "w") as f:
            f.write(rejection.email_body())

        print(f"\n❌ COA FAILED — REJECTION REPORT GENERATED")
        print(f"   Supplier:  {report.supplier_name}")
        print(f"   Lot:       {report.coa_lot_number}")
        print(f"   Reasons:   {len(report.rejection_reasons)} parameter(s) out of spec")
        print(f"   Report:    {path}")
        print("\n   Rejection email body:")
        print("   " + "\n   ".join(rejection.email_body().split("\n")))

        return {
            "action": "rejected",
            "supplier": report.supplier_name,
            "reasons": report.rejection_reasons,
            "report_path": path,
        }

    def _handle_deviation(self, report: ValidationReport, qty: float, price: float) -> dict:
        print(f"\n⚠️  COA DEVIATION — MANUAL REVIEW REQUIRED")
        print(f"   Supplier:   {report.supplier_name}")
        print(f"   Lot:        {report.coa_lot_number}")
        print(f"   Deviations: {len(report.deviation_notes)} parameter(s) borderline")
        for d in report.deviation_notes:
            print(f"     • {d}")
        print(f"   Action: Routed to QA review queue. No PO generated until approved.")

        # Save to review queue
        review_path = f"{self.output_dir}/review_{report.coa_lot_number}.json"
        with open(review_path, "w") as f:
            json.dump({
                "status": "pending_review",
                "report": report.to_dict(),
                "quantity_kg": qty,
                "unit_price_usd": price,
            }, f, indent=2)

        return {
            "action": "pending_review",
            "lot": report.coa_lot_number,
            "deviations": report.deviation_notes,
            "review_path": review_path,
        }

    def _queue_escrow_payment(self, po: PurchaseOrder):
        """
        Hook into stablecoin-b2b-sourcing payment orchestrator.
        In production: imports EscrowPaymentOrchestrator and creates PO.
        """
        print(f"   [ESCROW] Payment queued for {po.supplier_name} — ${po.total_usdc} USDC")
        # from stablecoin_b2b_sourcing.payment_flow import EscrowPaymentOrchestrator
        # orchestrator.create_po(supplier, po.inci_name, po.quantity_kg, po.unit_price_usd)


# ---------------------------------------------------------------------------
# Example
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from spec_builder import IngredientSpec
    from coa_validator import COAValidator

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

    coa_pass = {
        "lot_number": "SB-2026-0441",
        "purity_pct": 99.2, "moisture_pct": 0.3, "acid_value": 3.1, "peroxide_value": 2.8,
        "tpc_cfu_g": 40, "yeast_mold_cfu_g": 5,
        "staph_aureus": "absent", "e_coli": "absent", "pseudomonas": "absent",
        "lead_ppm": 1.2, "arsenic_ppm": 0.5, "cadmium_ppm": 0.1, "mercury_ppm": 0.02,
        "certifications": ["Organic", "Fair Trade"],
    }

    validator = COAValidator()
    report = validator.validate(spec, coa_pass, supplier_name="Nkemdirim Naturals Cooperative")
    report.print_report()

    trigger = SourcingTrigger(stablecoin_integration=False)
    result = trigger.process(
        report,
        quantity_kg=200,
        unit_price_usd=8.50,
        supplier_wallet="GBNKOSI...STELLAR_ADDR",
    )
    print(f"\nAction taken: {result}")
