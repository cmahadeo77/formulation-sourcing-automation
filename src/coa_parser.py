"""
COA Parser
Extracts structured data from supplier Certificate of Analysis documents.

Supports:
  - PDF text extraction (PyMuPDF)
  - Claude Vision for image-based or non-standard PDFs
  - Plain text / JSON COA submissions

Output: structured dict compatible with COAValidator.validate()
"""

import os
import json
import base64
import re
from pathlib import Path
from typing import Optional
import anthropic


# ---------------------------------------------------------------------------
# Extraction prompt
# ---------------------------------------------------------------------------

COA_EXTRACTION_PROMPT = """You are a cosmetic ingredient quality analyst. Extract all quality parameters
from this Certificate of Analysis (COA) document and return them as JSON.

Extract every value present. Use null for any parameter not found in the document.

Return this exact JSON structure:
{
  "ingredient_name": "string (INCI or common name as shown)",
  "supplier_name": "string",
  "lot_number": "string",
  "manufacture_date": "string or null",
  "expiry_date": "string or null",
  "purity_pct": number or null,
  "assay_pct": number or null,
  "ph": number or null,
  "moisture_pct": number or null,
  "water_content_pct": number or null,
  "acid_value": number or null,
  "peroxide_value": number or null,
  "saponification_value": number or null,
  "refractive_index": number or null,
  "specific_gravity": number or null,
  "viscosity_cps": number or null,
  "tpc_cfu_g": number or null,
  "yeast_mold_cfu_g": number or null,
  "staph_aureus": "string (absent/present/value) or null",
  "e_coli": "string (absent/present/value) or null",
  "pseudomonas": "string (absent/present/value) or null",
  "lead_ppm": number or null,
  "arsenic_ppm": number or null,
  "cadmium_ppm": number or null,
  "mercury_ppm": number or null,
  "pesticide_residues": "string or null",
  "certifications": ["list of certifications shown on document"],
  "country_of_origin": "string or null",
  "raw_text_excerpt": "first 200 chars of document for audit trail",
  "parser_confidence": "high|medium|low",
  "parser_notes": "any ambiguities or unusual formatting noted"
}

Return only valid JSON. No markdown, no explanation."""


# ---------------------------------------------------------------------------
# Parser
# ---------------------------------------------------------------------------

class COAParser:

    def __init__(self, api_key: Optional[str] = None):
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ["ANTHROPIC_API_KEY"]
        )

    # -----------------------------------------------------------------------
    # Public interface
    # -----------------------------------------------------------------------

    def parse_pdf(self, pdf_path: str) -> dict:
        """
        Parse a COA from a PDF file.
        Tries text extraction first; falls back to Claude Vision if text is sparse.
        """
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"COA file not found: {pdf_path}")

        # Try text extraction first (faster, cheaper)
        text = self._extract_pdf_text(pdf_path)

        if text and len(text.strip()) > 100:
            print(f"[COA Parser] Text extraction successful ({len(text)} chars) — using text mode")
            return self._parse_text(text, source=pdf_path)
        else:
            print(f"[COA Parser] Sparse text ({len(text)} chars) — falling back to Vision mode")
            return self._parse_pdf_vision(pdf_path)

    def parse_text(self, text: str, source: str = "text_input") -> dict:
        """Parse a COA from plain text."""
        return self._parse_text(text, source=source)

    def parse_image(self, image_path: str) -> dict:
        """Parse a COA from an image file (PNG, JPG, WEBP)."""
        return self._parse_image_file(image_path)

    # -----------------------------------------------------------------------
    # Internal — text path
    # -----------------------------------------------------------------------

    def _extract_pdf_text(self, pdf_path: str) -> str:
        """Extract text from PDF using PyMuPDF if available."""
        try:
            import fitz  # PyMuPDF
            doc = fitz.open(pdf_path)
            text = ""
            for page in doc:
                text += page.get_text()
            doc.close()
            return text
        except ImportError:
            print("[COA Parser] PyMuPDF not installed — install with: pip install pymupdf")
            return ""
        except Exception as e:
            print(f"[COA Parser] PDF text extraction error: {e}")
            return ""

    def _parse_text(self, text: str, source: str = "") -> dict:
        response = self.client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            messages=[{
                "role": "user",
                "content": f"{COA_EXTRACTION_PROMPT}\n\n---COA DOCUMENT---\n{text[:8000]}"
            }]
        )
        return self._clean_response(response.content[0].text, source)

    # -----------------------------------------------------------------------
    # Internal — vision path
    # -----------------------------------------------------------------------

    def _parse_pdf_vision(self, pdf_path: str) -> dict:
        """Convert PDF pages to images and send to Claude Vision."""
        try:
            import fitz
            doc = fitz.open(pdf_path)
            results = []
            for page_num in range(min(len(doc), 3)):  # Max 3 pages
                page = doc[page_num]
                mat = fitz.Matrix(2, 2)  # 2x zoom for readability
                pix = page.get_pixmap(matrix=mat)
                img_bytes = pix.tobytes("png")
                result = self._send_image_to_claude(img_bytes, "image/png", source=pdf_path)
                results.append(result)
            doc.close()
            return self._merge_page_results(results)
        except ImportError:
            raise ImportError("PyMuPDF required for PDF Vision mode: pip install pymupdf")

    def _parse_image_file(self, image_path: str) -> dict:
        path = Path(image_path)
        media_types = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
        media_type = media_types.get(path.suffix.lower(), "image/png")
        with open(image_path, "rb") as f:
            img_bytes = f.read()
        return self._send_image_to_claude(img_bytes, media_type, source=image_path)

    def _send_image_to_claude(self, img_bytes: bytes, media_type: str, source: str = "") -> dict:
        b64 = base64.standard_b64encode(img_bytes).decode("utf-8")
        response = self.client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            messages=[{
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {"type": "base64", "media_type": media_type, "data": b64},
                    },
                    {"type": "text", "text": COA_EXTRACTION_PROMPT},
                ],
            }]
        )
        return self._clean_response(response.content[0].text, source)

    # -----------------------------------------------------------------------
    # Utilities
    # -----------------------------------------------------------------------

    def _clean_response(self, raw: str, source: str = "") -> dict:
        """Parse JSON from Claude response."""
        raw = raw.strip()
        if raw.startswith("```"):
            parts = raw.split("```")
            raw = parts[1] if len(parts) > 1 else raw
            if raw.startswith("json"):
                raw = raw[4:]

        data = json.loads(raw.strip())
        data["_source_file"] = source
        return data

    def _merge_page_results(self, results: list[dict]) -> dict:
        """Merge multi-page COA extractions — prefer non-null values from later pages."""
        if not results:
            return {}
        merged = results[0].copy()
        for page_result in results[1:]:
            for key, val in page_result.items():
                if merged.get(key) is None and val is not None:
                    merged[key] = val
                # Merge certification lists
                if key == "certifications" and isinstance(val, list):
                    existing = merged.get("certifications") or []
                    merged["certifications"] = list(set(existing + val))
        return merged

    def print_extracted(self, coa: dict):
        """Pretty-print extracted COA data."""
        print(f"\n{'='*60}")
        print(f"PARSED COA — {coa.get('ingredient_name', 'Unknown')}")
        print(f"{'='*60}")
        print(f"  Supplier:      {coa.get('supplier_name')}")
        print(f"  Lot #:         {coa.get('lot_number')}")
        print(f"  Confidence:    {coa.get('parser_confidence', 'N/A')}")
        print(f"  Origin:        {coa.get('country_of_origin')}")
        print(f"  Certifications:{coa.get('certifications')}")
        print(f"\n  --- Physical / Chemical ---")
        for key in ["purity_pct", "assay_pct", "ph", "moisture_pct", "acid_value", "peroxide_value"]:
            val = coa.get(key)
            if val is not None:
                print(f"  {key:<30} {val}")
        print(f"\n  --- Microbial ---")
        for key in ["tpc_cfu_g", "yeast_mold_cfu_g", "staph_aureus", "e_coli", "pseudomonas"]:
            val = coa.get(key)
            if val is not None:
                print(f"  {key:<30} {val}")
        print(f"\n  --- Heavy Metals (ppm) ---")
        for key in ["lead_ppm", "arsenic_ppm", "cadmium_ppm", "mercury_ppm"]:
            val = coa.get(key)
            if val is not None:
                print(f"  {key:<30} {val}")
        if coa.get("parser_notes"):
            print(f"\n  Parser notes: {coa['parser_notes']}")
        print()


# ---------------------------------------------------------------------------
# Example usage
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = COAParser()

    # --- Example: parse from plain text (simulates pasted COA content) ---
    sample_coa_text = """
    CERTIFICATE OF ANALYSIS

    Product:        Raw Shea Butter (Grade A, Unrefined)
    INCI Name:      Butyrospermum Parkii (Shea) Butter
    Supplier:       Nkemdirim Naturals Cooperative
    Country:        Ghana
    Lot Number:     SB-2026-0441
    Manufacture:    2026-02-15
    Best Before:    2028-02-15

    PHYSICAL & CHEMICAL ANALYSIS
    Appearance:             Ivory/cream solid
    Odor:                   Characteristic, nutty
    Purity (%):             99.2
    Moisture & Volatiles:   0.28%
    Acid Value:             3.1 mg KOH/g
    Peroxide Value:         2.8 mEq O2/kg
    Saponification Value:   178 mg KOH/g
    Refractive Index:       1.4650

    MICROBIOLOGICAL ANALYSIS
    Total Plate Count:      40 CFU/g
    Yeast & Mold:           <5 CFU/g
    Staphylococcus aureus:  Absent in 1g
    Escherichia coli:       Absent in 1g
    Pseudomonas aeruginosa: Absent in 1g

    HEAVY METALS
    Lead (Pb):              1.2 ppm
    Arsenic (As):           0.48 ppm
    Cadmium (Cd):           0.09 ppm
    Mercury (Hg):           <0.01 ppm

    CERTIFICATIONS
    USDA Certified Organic
    Fair Trade Certified
    Cosmos Natural

    Authorized by: Quality Control Dept
    """

    print("Parsing COA from text...")
    coa = parser.parse_text(sample_coa_text, source="sample_shea_coa.txt")
    parser.print_extracted(coa)

    # --- Now validate against spec ---
    import sys
    sys.path.insert(0, ".")
    from spec_builder import IngredientSpec
    from coa_validator import COAValidator
    from sourcing_trigger import SourcingTrigger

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

    validator = COAValidator()
    report = validator.validate(spec, coa, supplier_name=coa.get("supplier_name", "Unknown"))
    report.print_report()

    trigger = SourcingTrigger()
    result = trigger.process(report, quantity_kg=200, unit_price_usd=8.50)
    print(f"Sourcing action: {result['action']}")
