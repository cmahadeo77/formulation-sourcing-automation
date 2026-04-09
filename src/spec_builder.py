"""
Spec Builder
Converts a Formula into per-ingredient specification sheets.

Each ingredient spec defines the acceptance criteria a supplier COA must meet:
- Purity / assay %
- pH range
- Microbial limits (TPC, yeast/mold, pathogens)
- Heavy metals (Pb, As, Cd, Hg)
- Moisture content
- Specific gravity / refractive index (where applicable)
- Required certifications
"""

from dataclasses import dataclass, field, asdict
from typing import Optional
import json
import os

from formulation_engine import Formula, Ingredient


# ---------------------------------------------------------------------------
# Industry-standard default limits by ingredient category
# ---------------------------------------------------------------------------

# Microbial limits (CFU/g) — based on ISO 17516 / USP <61>
MICROBIAL_DEFAULTS = {
    "rinse-off": {
        "tpc": 1000,
        "yeast_mold": 100,
        "staph_aureus": 0,   # absent in 1g/mL
        "e_coli": 0,
        "pseudomonas": 0,
    },
    "leave-on": {
        "tpc": 100,
        "yeast_mold": 10,
        "staph_aureus": 0,
        "e_coli": 0,
        "pseudomonas": 0,
    },
    "raw_material": {
        "tpc": 100,
        "yeast_mold": 10,
        "staph_aureus": 0,
        "e_coli": 0,
        "pseudomonas": 0,
    },
}

# Heavy metal limits (ppm) — EU Cosmetics Regulation / USP
HEAVY_METAL_DEFAULTS = {
    "lead_pb_ppm": 10,
    "arsenic_as_ppm": 3,
    "cadmium_cd_ppm": 1,
    "mercury_hg_ppm": 1,
    "antimony_sb_ppm": 5,
}

# Purity minimums and pH ranges by ingredient function
FUNCTION_SPEC_DEFAULTS: dict[str, dict] = {
    "emollient": {
        "purity_min_pct": 98.0,
        "ph_min": None,
        "ph_max": None,
        "moisture_max_pct": 0.5,
        "acid_value_max": 5.0,
        "peroxide_value_max": 5.0,
    },
    "humectant": {
        "purity_min_pct": 99.0,
        "ph_min": 4.5,
        "ph_max": 7.5,
        "moisture_max_pct": 1.0,
    },
    "emulsifier": {
        "purity_min_pct": 95.0,
        "ph_min": 4.0,
        "ph_max": 8.0,
        "moisture_max_pct": 2.0,
        "hlb_value": None,          # fill in per ingredient
    },
    "preservative": {
        "purity_min_pct": 99.0,
        "ph_min": None,
        "ph_max": None,
        "moisture_max_pct": 0.5,
    },
    "active": {
        "purity_min_pct": 97.0,
        "ph_min": 3.0,
        "ph_max": 8.0,
        "moisture_max_pct": 5.0,
    },
    "botanical": {
        "purity_min_pct": 95.0,
        "ph_min": 4.0,
        "ph_max": 7.0,
        "moisture_max_pct": 10.0,
    },
    "fragrance": {
        "purity_min_pct": 98.0,
        "ph_min": None,
        "ph_max": None,
        "moisture_max_pct": 0.2,
        "allergen_declaration_required": True,
    },
    "thickener": {
        "purity_min_pct": 95.0,
        "ph_min": 4.0,
        "ph_max": 8.0,
        "moisture_max_pct": 15.0,
    },
    "solvent": {
        "purity_min_pct": 99.5,
        "ph_min": 5.0,
        "ph_max": 8.0,
        "moisture_max_pct": 0.1,
    },
    "default": {
        "purity_min_pct": 98.0,
        "ph_min": 4.0,
        "ph_max": 8.0,
        "moisture_max_pct": 2.0,
    },
}


# ---------------------------------------------------------------------------
# Ingredient Spec dataclass
# ---------------------------------------------------------------------------

@dataclass
class IngredientSpec:
    inci_name: str
    common_name: str
    cas_number: str
    function: str
    usage_pct: float

    # Purity / assay
    purity_min_pct: Optional[float] = None

    # pH
    ph_min: Optional[float] = None
    ph_max: Optional[float] = None

    # Moisture
    moisture_max_pct: Optional[float] = None

    # Lipid-specific
    acid_value_max: Optional[float] = None
    peroxide_value_max: Optional[float] = None

    # Microbial (CFU/g or mL)
    microbial_tpc_max: Optional[int] = None
    microbial_yeast_mold_max: Optional[int] = None
    microbial_staph_absent: bool = True
    microbial_ecoli_absent: bool = True
    microbial_pseudomonas_absent: bool = True

    # Heavy metals (ppm)
    lead_pb_max_ppm: Optional[float] = None
    arsenic_as_max_ppm: Optional[float] = None
    cadmium_cd_max_ppm: Optional[float] = None
    mercury_hg_max_ppm: Optional[float] = None

    # Certifications
    required_certifications: list[str] = field(default_factory=list)
    preferred_certifications: list[str] = field(default_factory=list)

    # Regulatory
    regulatory_flags: list[str] = field(default_factory=list)
    allergen_declaration_required: bool = False

    # Additional notes
    notes: str = ""

    def to_dict(self):
        return asdict(self)

    def summary(self) -> str:
        lines = [
            f"INGREDIENT SPEC: {self.inci_name}",
            f"  CAS: {self.cas_number} | Function: {self.function} | Usage: {self.usage_pct}%",
            f"  Purity ≥ {self.purity_min_pct}%",
        ]
        if self.ph_min or self.ph_max:
            lines.append(f"  pH: {self.ph_min} – {self.ph_max}")
        if self.moisture_max_pct:
            lines.append(f"  Moisture ≤ {self.moisture_max_pct}%")
        if self.acid_value_max:
            lines.append(f"  Acid Value ≤ {self.acid_value_max} mg KOH/g")
        if self.peroxide_value_max:
            lines.append(f"  Peroxide Value ≤ {self.peroxide_value_max} mEq/kg")
        lines.append(f"  Microbial TPC ≤ {self.microbial_tpc_max} CFU/g | Y/M ≤ {self.microbial_yeast_mold_max}")
        lines.append(f"  Heavy Metals: Pb≤{self.lead_pb_max_ppm}ppm As≤{self.arsenic_as_max_ppm}ppm Cd≤{self.cadmium_cd_max_ppm}ppm Hg≤{self.mercury_hg_max_ppm}ppm")
        if self.required_certifications:
            lines.append(f"  Required Certs: {', '.join(self.required_certifications)}")
        if self.regulatory_flags:
            lines.append(f"  Regulatory Flags: {', '.join(self.regulatory_flags)}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# Spec Builder
# ---------------------------------------------------------------------------

class SpecBuilder:

    def __init__(self, product_type: str = "leave-on"):
        self.product_type = product_type
        self.microbial_limits = MICROBIAL_DEFAULTS.get(product_type, MICROBIAL_DEFAULTS["raw_material"])

    def build_spec(self, ingredient: Ingredient) -> IngredientSpec:
        """Build a full spec sheet for a single ingredient."""
        function_key = ingredient.function.lower()

        # Find best matching function defaults
        func_defaults = FUNCTION_SPEC_DEFAULTS.get(function_key)
        if not func_defaults:
            for key in FUNCTION_SPEC_DEFAULTS:
                if key in function_key or function_key in key:
                    func_defaults = FUNCTION_SPEC_DEFAULTS[key]
                    break
        if not func_defaults:
            func_defaults = FUNCTION_SPEC_DEFAULTS["default"]

        spec = IngredientSpec(
            inci_name=ingredient.inci_name,
            common_name=ingredient.common_name,
            cas_number=ingredient.cas_number,
            function=ingredient.function,
            usage_pct=ingredient.usage_typical_pct,

            purity_min_pct=func_defaults.get("purity_min_pct"),
            ph_min=func_defaults.get("ph_min"),
            ph_max=func_defaults.get("ph_max"),
            moisture_max_pct=func_defaults.get("moisture_max_pct"),
            acid_value_max=func_defaults.get("acid_value_max"),
            peroxide_value_max=func_defaults.get("peroxide_value_max"),
            allergen_declaration_required=func_defaults.get("allergen_declaration_required", False),

            microbial_tpc_max=self.microbial_limits["tpc"],
            microbial_yeast_mold_max=self.microbial_limits["yeast_mold"],

            lead_pb_max_ppm=HEAVY_METAL_DEFAULTS["lead_pb_ppm"],
            arsenic_as_max_ppm=HEAVY_METAL_DEFAULTS["arsenic_as_ppm"],
            cadmium_cd_max_ppm=HEAVY_METAL_DEFAULTS["cadmium_cd_ppm"],
            mercury_hg_max_ppm=HEAVY_METAL_DEFAULTS["mercury_hg_ppm"],

            required_certifications=[
                c for c in ingredient.certifications_preferred
                if c in ("Organic", "Cosmos", "Ecocert", "Fair Trade")
            ],
            preferred_certifications=ingredient.certifications_preferred,
            regulatory_flags=ingredient.regulatory_flags,
            notes=ingredient.notes,
        )

        return spec

    def build_all(self, formula: Formula) -> list[IngredientSpec]:
        """Build spec sheets for all ingredients in a formula."""
        return [self.build_spec(ing) for ing in formula.ingredients]

    def save(self, specs: list[IngredientSpec], formula_name: str, output_dir: str = "data/formulations") -> str:
        os.makedirs(output_dir, exist_ok=True)
        safe_name = formula_name.lower().replace(" ", "_")
        path = f"{output_dir}/{safe_name}_specs.json"
        with open(path, "w") as f:
            json.dump([s.to_dict() for s in specs], f, indent=2)
        print(f"Specs saved: {path}")
        return path

    def print_all(self, specs: list[IngredientSpec]):
        print(f"\n{'='*65}")
        print(f"INGREDIENT SPECIFICATION SHEETS ({len(specs)} ingredients)")
        print(f"{'='*65}")
        for spec in specs:
            print(f"\n{spec.summary()}")
        print()


# ---------------------------------------------------------------------------
# Example usage
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from formulation_engine import FormulationEngine

    engine = FormulationEngine()
    brief = {
        "product_type": "face moisturizer",
        "skin_type": "dry to normal",
        "claims": ["hydrating", "clean label", "vegan"],
        "clean_label": True,
        "regulatory_market": "US+EU",
        "avoid": ["parabens", "silicones"],
        "preferred_origins": ["Africa", "certified organic"],
        "notes": "Shea butter preferred.",
    }

    formula = engine.generate(brief)
    engine.print_formula(formula)

    builder = SpecBuilder(product_type="leave-on")
    specs = builder.build_all(formula)
    builder.print_all(specs)
    builder.save(specs, formula.product_name)
