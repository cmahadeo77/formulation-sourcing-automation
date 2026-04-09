"""
Formulation Engine
Personal Care Products — AI-Powered INCI Formula Generator

Takes a plain-language product brief and returns a structured formula:
- INCI ingredient list with usage % ranges
- Functional role per ingredient
- Regulatory flags (EU, Prop 65, REACH)
- Phase assignment (water, oil, cool-down, etc.)

Requires: ANTHROPIC_API_KEY in environment
"""

import os
import json
from dataclasses import dataclass, field, asdict
from typing import Optional
import anthropic


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class Ingredient:
    inci_name: str
    common_name: str
    cas_number: str
    function: str                    # e.g. "emollient", "humectant", "preservative"
    phase: str                       # "water", "oil", "emulsifier", "cool-down", "active"
    usage_min_pct: float
    usage_max_pct: float
    usage_typical_pct: float
    regulatory_flags: list[str] = field(default_factory=list)
    certifications_preferred: list[str] = field(default_factory=list)
    notes: str = ""


@dataclass
class Formula:
    product_name: str
    product_type: str                # moisturizer, cleanser, serum, etc.
    target_claims: list[str]
    skin_type: str
    regulatory_market: str           # "US", "EU", "US+EU", etc.
    clean_label: bool
    ingredients: list[Ingredient] = field(default_factory=list)
    formula_notes: str = ""
    total_typical_pct: float = 0.0

    def validate_totals(self):
        self.total_typical_pct = sum(i.usage_typical_pct for i in self.ingredients)
        return abs(self.total_typical_pct - 100.0) < 0.5

    def to_dict(self):
        return asdict(self)

    def to_spec_brief(self) -> str:
        """Returns a text summary for spec builder input."""
        lines = [f"Formula: {self.product_name}", f"Type: {self.product_type}", ""]
        for ing in self.ingredients:
            lines.append(
                f"- {ing.inci_name} | {ing.usage_typical_pct}% | {ing.function} | Phase: {ing.phase}"
            )
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Prompt templates
# ---------------------------------------------------------------------------

FORMULATION_SYSTEM_PROMPT = """You are an expert cosmetic chemist with 20 years of experience
formulating personal care products. You have deep knowledge of:
- INCI nomenclature and ingredient functions
- Usage % ranges per industry standards and regulatory limits
- EU Cosmetics Regulation (EC 1223/2009), US FDA requirements, Prop 65
- Clean beauty / natural formulation principles
- Phase chemistry (water phase, oil phase, emulsification, cool-down additions)

When given a product brief, return a JSON formulation with this exact structure:
{
  "product_name": "string",
  "product_type": "string",
  "formula_notes": "string (key formulation considerations)",
  "ingredients": [
    {
      "inci_name": "string (official INCI)",
      "common_name": "string",
      "cas_number": "string",
      "function": "string (primary function)",
      "phase": "string (water|oil|emulsifier|active|cool-down|adjust)",
      "usage_min_pct": float,
      "usage_max_pct": float,
      "usage_typical_pct": float,
      "regulatory_flags": ["list of any EU restricted/limited ingredient notes, Prop 65, etc."],
      "certifications_preferred": ["Organic", "Fair Trade", "Cosmos", etc. if applicable],
      "notes": "string (sourcing or formulation note)"
    }
  ]
}

Ensure usage_typical_pct values sum to exactly 100.0.
Return only valid JSON — no markdown, no explanation outside the JSON."""


def build_user_prompt(brief: dict) -> str:
    return f"""Product Brief:
- Product type: {brief.get('product_type', 'moisturizer')}
- Target skin type: {brief.get('skin_type', 'normal')}
- Key claims: {', '.join(brief.get('claims', []))}
- Clean label / natural: {brief.get('clean_label', True)}
- Regulatory market: {brief.get('regulatory_market', 'US+EU')}
- Avoid ingredients: {', '.join(brief.get('avoid', []))}
- Preferred ingredient origins: {', '.join(brief.get('preferred_origins', []))}
- Additional notes: {brief.get('notes', '')}

Generate a complete, production-ready formula."""


# ---------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------

class FormulationEngine:

    def __init__(self, api_key: Optional[str] = None):
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ["ANTHROPIC_API_KEY"]
        )

    def generate(self, brief: dict) -> Formula:
        """
        Generate a formula from a product brief.

        Args:
            brief: dict with keys: product_type, skin_type, claims, clean_label,
                   regulatory_market, avoid, preferred_origins, notes

        Returns:
            Formula dataclass
        """
        response = self.client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=4096,
            system=FORMULATION_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": build_user_prompt(brief)}],
        )

        raw = response.content[0].text.strip()

        # Strip markdown code fences if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]

        data = json.loads(raw)

        ingredients = [Ingredient(**ing) for ing in data["ingredients"]]

        formula = Formula(
            product_name=data.get("product_name", brief.get("product_type", "Formula")),
            product_type=brief.get("product_type", ""),
            target_claims=brief.get("claims", []),
            skin_type=brief.get("skin_type", ""),
            regulatory_market=brief.get("regulatory_market", "US"),
            clean_label=brief.get("clean_label", True),
            ingredients=ingredients,
            formula_notes=data.get("formula_notes", ""),
        )

        formula.validate_totals()
        return formula

    def save(self, formula: Formula, output_dir: str = "data/formulations") -> str:
        os.makedirs(output_dir, exist_ok=True)
        safe_name = formula.product_name.lower().replace(" ", "_")
        path = f"{output_dir}/{safe_name}.json"
        with open(path, "w") as f:
            json.dump(formula.to_dict(), f, indent=2)
        print(f"Formula saved: {path}")
        return path

    def print_formula(self, formula: Formula):
        print(f"\n{'='*65}")
        print(f"FORMULA: {formula.product_name}")
        print(f"Type: {formula.product_type} | Skin: {formula.skin_type} | Market: {formula.regulatory_market}")
        print(f"Claims: {', '.join(formula.target_claims)}")
        print(f"{'='*65}")

        phases = {}
        for ing in formula.ingredients:
            phases.setdefault(ing.phase, []).append(ing)

        for phase, ings in phases.items():
            print(f"\n  [{phase.upper()} PHASE]")
            for ing in ings:
                flags = f"  ⚠ {', '.join(ing.regulatory_flags)}" if ing.regulatory_flags else ""
                certs = f"  ✓ {', '.join(ing.certifications_preferred)}" if ing.certifications_preferred else ""
                print(f"  {ing.inci_name:<45} {ing.usage_typical_pct:>5}%  ({ing.function}){flags}{certs}")

        print(f"\n  TOTAL: {formula.total_typical_pct:.1f}%")
        if formula.formula_notes:
            print(f"\n  Notes: {formula.formula_notes}")
        print()


# ---------------------------------------------------------------------------
# Example usage
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    engine = FormulationEngine()

    brief = {
        "product_type": "face moisturizer",
        "skin_type": "dry to normal",
        "claims": ["deeply hydrating", "clean label", "vegan", "natural origin"],
        "clean_label": True,
        "regulatory_market": "US+EU",
        "avoid": ["parabens", "silicones", "PEGs", "synthetic fragrance"],
        "preferred_origins": ["Africa", "South America", "certified organic"],
        "notes": "Targeting natural personal care market. Shea butter and plant oils preferred.",
    }

    print("Generating formula from brief...")
    formula = engine.generate(brief)
    engine.print_formula(formula)
    engine.save(formula)
    print("Formula spec brief (for spec_builder.py):")
    print(formula.to_spec_brief())
