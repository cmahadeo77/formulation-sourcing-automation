"""
Competitive Analyzer
Compares an in-development formula against current market products.

Uses Claude to identify:
  - Ingredient overlap (how common is your formula vs market)
  - Claim differentiation (what you have that others don't)
  - White space (claims/ingredients with unmet demand)
  - Trend alignment (are your key actives rising or falling)
  - Positioning recommendations

Hooks:
  - Into formulation_engine.py: market context informs formula generation
  - Into dashboard: side-by-side comparison panel
"""

import os
import json
from dataclasses import dataclass, field
from typing import Optional
from collections import Counter
import anthropic

from formulation_engine import Formula
from market_scanner import MarketSnapshot, MarketProduct, TrendSignal


# ---------------------------------------------------------------------------
# Output models
# ---------------------------------------------------------------------------

@dataclass
class IngredientOverlap:
    inci_name: str
    in_your_formula: bool
    market_frequency: int        # how many market products contain it
    trend_score: Optional[int]
    trend_direction: Optional[str]
    assessment: str              # "commodity", "differentiator", "white space", "trending"


@dataclass
class CompetitiveReport:
    formula_name: str
    category: str
    market_product_count: int

    # Ingredient analysis
    ingredient_overlaps: list[IngredientOverlap] = field(default_factory=list)

    # Claim analysis
    your_claims: list[str] = field(default_factory=list)
    market_claim_frequency: dict = field(default_factory=dict)
    unique_claims: list[str] = field(default_factory=list)       # yours not in market
    missing_claims: list[str] = field(default_factory=list)      # market has, you don't

    # White space
    white_space_opportunities: list[str] = field(default_factory=list)

    # AI strategic analysis
    strategic_summary: str = ""
    differentiation_angles: list[str] = field(default_factory=list)
    risk_flags: list[str] = field(default_factory=list)
    recommendations: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "formula": self.formula_name,
            "category": self.category,
            "market_products_compared": self.market_product_count,
            "unique_claims": self.unique_claims,
            "missing_claims": self.missing_claims,
            "white_space": self.white_space_opportunities,
            "strategic_summary": self.strategic_summary,
            "differentiation_angles": self.differentiation_angles,
            "risk_flags": self.risk_flags,
            "recommendations": self.recommendations,
        }

    def print_report(self):
        icons = {"commodity": "◦", "differentiator": "★", "white space": "○", "trending": "↑"}
        print(f"\n{'='*65}")
        print(f"COMPETITIVE ANALYSIS: {self.formula_name}")
        print(f"Category: {self.category} | Compared against {self.market_product_count} market products")
        print(f"{'='*65}")

        print(f"\n  INGREDIENT POSITIONING:")
        for ing in sorted(self.ingredient_overlaps, key=lambda x: -x.market_frequency):
            icon = icons.get(ing.assessment, "·")
            trend_str = f"  [{ing.trend_direction} {ing.trend_score}/100]" if ing.trend_score else ""
            status = "✓ yours" if ing.in_your_formula else "  market"
            print(f"  {icon} {ing.inci_name:<45} {ing.market_frequency:>3} products  {status}{trend_str}")

        print(f"\n  YOUR UNIQUE CLAIMS (not common in market):")
        for c in self.unique_claims or ["None identified"]:
            print(f"    + {c}")

        print(f"\n  CLAIMS YOU'RE MISSING (common in market):")
        for c in self.missing_claims or ["None — good coverage"]:
            print(f"    - {c}")

        print(f"\n  WHITE SPACE OPPORTUNITIES:")
        for ws in self.white_space_opportunities or ["None identified"]:
            print(f"    → {ws}")

        print(f"\n  STRATEGIC SUMMARY:")
        print(f"    {self.strategic_summary}")

        print(f"\n  DIFFERENTIATION ANGLES:")
        for d in self.differentiation_angles:
            print(f"    • {d}")

        if self.risk_flags:
            print(f"\n  RISK FLAGS:")
            for r in self.risk_flags:
                print(f"    ⚠ {r}")

        print(f"\n  RECOMMENDATIONS:")
        for rec in self.recommendations:
            print(f"    → {rec}")
        print()


# ---------------------------------------------------------------------------
# Competitive Analyzer
# ---------------------------------------------------------------------------

ANALYSIS_SYSTEM_PROMPT = """You are a senior cosmetic industry analyst with expertise in product
positioning, ingredient trends, and competitive strategy for personal care brands.

Analyze the provided formula and market data, then return a JSON competitive assessment with this structure:
{
  "strategic_summary": "2-3 sentence summary of where this formula stands vs market",
  "differentiation_angles": ["list of genuine competitive advantages"],
  "risk_flags": ["list of risks — crowded claims, commodity ingredients, trend headwinds"],
  "recommendations": ["actionable suggestions to strengthen positioning"],
  "white_space_opportunities": ["unmet claims or ingredient combinations not in market"],
  "unique_claims_assessment": "brief note on formula's claim uniqueness",
  "market_timing": "assessment of whether this is early, on-trend, or late to market"
}

Be specific, direct, and commercially focused. No generic advice."""


class CompetitiveAnalyzer:

    def __init__(self, api_key: Optional[str] = None):
        self.client = anthropic.Anthropic(
            api_key=api_key or os.environ["ANTHROPIC_API_KEY"]
        )

    def analyze(self, formula: Formula, snapshot: MarketSnapshot) -> CompetitiveReport:
        """
        Compare in-development formula against market snapshot.
        """
        print(f"[CompetitiveAnalyzer] Comparing {formula.product_name} vs {len(snapshot.products)} market products...")

        # --- Build ingredient overlap matrix ---
        your_inci = {ing.inci_name.upper() for ing in formula.ingredients}
        market_inci_counts = Counter()
        for product in snapshot.products:
            for inci in product.inci_list:
                market_inci_counts[inci.upper()] += 1

        trend_lookup = {t.keyword.lower(): t for t in snapshot.trends}

        all_inci = your_inci | set(market_inci_counts.keys())
        overlaps = []
        for inci in all_inci:
            freq = market_inci_counts.get(inci, 0)
            in_formula = inci in your_inci

            trend = trend_lookup.get(inci.lower())
            if trend is None:
                # Try partial match
                for kw, t in trend_lookup.items():
                    if kw in inci.lower() or inci.lower() in kw:
                        trend = t
                        break

            # Classify
            if in_formula and freq == 0:
                assessment = "white space"
            elif in_formula and freq <= 2:
                assessment = "differentiator"
            elif trend and trend.direction == "rising":
                assessment = "trending"
            else:
                assessment = "commodity"

            overlaps.append(IngredientOverlap(
                inci_name=inci,
                in_your_formula=in_formula,
                market_frequency=freq,
                trend_score=trend.trend_score if trend else None,
                trend_direction=trend.direction if trend else None,
                assessment=assessment,
            ))

        # --- Claim comparison ---
        your_claims = formula.target_claims
        market_claim_freq = dict(snapshot.top_claims)
        unique_claims = [c for c in your_claims if c not in market_claim_freq]
        missing_claims = [
            c for c, count in market_claim_freq.items()
            if c not in your_claims and count >= 3
        ]

        # --- AI strategic analysis ---
        strategic = self._run_strategic_analysis(formula, snapshot, overlaps, unique_claims, missing_claims)

        return CompetitiveReport(
            formula_name=formula.product_name,
            category=formula.product_type,
            market_product_count=len(snapshot.products),
            ingredient_overlaps=overlaps,
            your_claims=your_claims,
            market_claim_frequency=market_claim_freq,
            unique_claims=unique_claims,
            missing_claims=missing_claims,
            white_space_opportunities=strategic.get("white_space_opportunities", []),
            strategic_summary=strategic.get("strategic_summary", ""),
            differentiation_angles=strategic.get("differentiation_angles", []),
            risk_flags=strategic.get("risk_flags", []),
            recommendations=strategic.get("recommendations", []),
        )

    def _run_strategic_analysis(
        self,
        formula: Formula,
        snapshot: MarketSnapshot,
        overlaps: list[IngredientOverlap],
        unique_claims: list[str],
        missing_claims: list[str],
    ) -> dict:
        """Send context to Claude for strategic analysis."""

        formula_summary = formula.to_spec_brief()
        top_market_inci = [i for i, _ in snapshot.top_ingredients[:15]]
        top_claims = [c for c, _ in snapshot.top_claims[:8]]
        trend_summary = [
            f"{t.keyword}: {t.direction} ({t.trend_score}/100)"
            for t in snapshot.trends
        ]
        differentiators = [o.inci_name for o in overlaps if o.assessment == "differentiator" and o.in_your_formula]
        white_space_inci = [o.inci_name for o in overlaps if o.assessment == "white space"]

        user_content = f"""
IN-DEVELOPMENT FORMULA:
{formula_summary}

YOUR CLAIMS: {', '.join(formula.target_claims)}
REGULATORY MARKET: {formula.regulatory_market}
CLEAN LABEL: {formula.clean_label}

MARKET CONTEXT ({snapshot.category} — {len(snapshot.products)} products analyzed):
Top ingredients in market: {', '.join(top_market_inci)}
Top claims in market: {', '.join(top_claims)}
Your unique ingredients (not common in market): {', '.join(white_space_inci[:8])}
Your differentiating ingredients (rare in market): {', '.join(differentiators[:8])}
Claims you have that market doesn't: {', '.join(unique_claims) or 'None'}
Claims market has that you're missing: {', '.join(missing_claims) or 'None'}

INGREDIENT TREND DATA:
{chr(10).join(trend_summary)}

Provide a strategic competitive analysis.
"""

        response = self.client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            system=ANALYSIS_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_content}],
        )

        raw = response.content[0].text.strip()
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
        return json.loads(raw.strip())


# ---------------------------------------------------------------------------
# Hook: market-informed formula generation
# ---------------------------------------------------------------------------

def build_market_context_brief(snapshot: MarketSnapshot) -> str:
    """
    Returns a market context string to inject into formulation_engine briefs.
    This hooks the scanner output into the formula generator — market awareness
    before a single ingredient is chosen.
    """
    top_inci = [i for i, _ in snapshot.top_ingredients[:8]]
    top_claims = [c for c, _ in snapshot.top_claims[:5]]
    rising = [t.keyword for t in snapshot.trends if t.direction == "rising"]
    declining = [t.keyword for t in snapshot.trends if t.direction == "declining"]

    return (
        f"Market context for {snapshot.category} ({snapshot.product_count} products analyzed): "
        f"Common market ingredients to avoid over-relying on: {', '.join(top_inci[:5])}. "
        f"Saturated claims to differentiate from: {', '.join(top_claims)}. "
        f"Rising ingredient trends to consider: {', '.join(rising[:4])}. "
        f"Declining ingredients to avoid: {', '.join(declining[:3])}."
    )


# ---------------------------------------------------------------------------
# Example
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import sys
    sys.path.insert(0, ".")
    from formulation_engine import FormulationEngine
    from market_scanner import MarketScanner

    # 1. Scan the market
    scanner = MarketScanner()
    snapshot = scanner.scan(
        category="face moisturizer",
        track_ingredients=["niacinamide", "hyaluronic acid", "shea butter", "retinol", "bakuchiol", "ceramide", "squalane"],
        max_products=20,
    )
    scanner.print_snapshot(snapshot)

    # 2. Generate formula with market context injected
    market_context = build_market_context_brief(snapshot)
    engine = FormulationEngine()
    brief = {
        "product_type": "face moisturizer",
        "skin_type": "dry to normal",
        "claims": ["hydrating", "clean label", "vegan", "natural origin"],
        "clean_label": True,
        "regulatory_market": "US+EU",
        "avoid": ["parabens", "silicones"],
        "preferred_origins": ["Africa", "certified organic"],
        "notes": f"Shea butter preferred. {market_context}",
    }
    formula = engine.generate(brief)
    engine.print_formula(formula)

    # 3. Run competitive analysis
    analyzer = CompetitiveAnalyzer()
    report = analyzer.analyze(formula, snapshot)
    report.print_report()
