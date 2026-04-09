"""
Market Scanner
Pulls current market product data to compare against in-development formulas.

Data sources:
  - Open Beauty Facts API (free, open — real product data)
  - Google Trends via pytrends (ingredient/claim momentum)
  - Manual comp set input (for brands not in Open Beauty Facts)

Output: structured market data for competitive_analyzer.py
"""

import os
import json
import time
import requests
from dataclasses import dataclass, field, asdict
from typing import Optional
from pathlib import Path


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class MarketProduct:
    product_name: str
    brand: str
    category: str
    inci_list: list[str]
    claims: list[str]
    certifications: list[str]
    price_usd: Optional[float]
    retailer: Optional[str]
    source: str                     # "open_beauty_facts" | "manual"
    barcode: Optional[str] = None
    country: Optional[str] = None
    url: Optional[str] = None
    raw_data: dict = field(default_factory=dict)

    def key_actives(self) -> list[str]:
        """Return ingredients likely to be actives (appearing after water/glycerin in INCI)."""
        common_bases = {
            "aqua", "water", "glycerin", "glycerol", "butylene glycol",
            "propanediol", "alcohol denat", "alcohol", "sodium chloride",
        }
        return [i for i in self.inci_list if i.lower() not in common_bases][:10]


@dataclass
class TrendSignal:
    keyword: str
    trend_score: int          # 0–100 (Google Trends scale)
    direction: str            # "rising" | "stable" | "declining"
    related_queries: list[str] = field(default_factory=list)
    notes: str = ""


@dataclass
class MarketSnapshot:
    category: str
    query_date: str
    products: list[MarketProduct] = field(default_factory=list)
    trends: list[TrendSignal] = field(default_factory=list)
    top_ingredients: list[tuple] = field(default_factory=list)   # (inci_name, count)
    top_claims: list[tuple] = field(default_factory=list)        # (claim, count)

    def to_dict(self):
        return {
            "category": self.category,
            "query_date": self.query_date,
            "product_count": len(self.products),
            "products": [asdict(p) for p in self.products],
            "trends": [asdict(t) for t in self.trends],
            "top_ingredients": self.top_ingredients,
            "top_claims": self.top_claims,
        }


# ---------------------------------------------------------------------------
# Open Beauty Facts client
# ---------------------------------------------------------------------------

OBF_SEARCH_URL = "https://world.openbeautyfacts.org/cgi/search.pl"
OBF_PRODUCT_URL = "https://world.openbeautyfacts.org/api/v2/product/{barcode}.json"


class OpenBeautyFactsClient:
    """
    Queries the Open Beauty Facts database.
    Free, no API key required. Rate-limit: be polite (1 req/sec).
    """

    HEADERS = {"User-Agent": "FormulationResearch/1.0 (hello@arikina.com)"}

    def search_by_category(self, category: str, max_results: int = 20) -> list[MarketProduct]:
        """Search products by category keyword."""
        params = {
            "search_terms": category,
            "search_simple": 1,
            "action": "process",
            "json": 1,
            "page_size": min(max_results, 50),
            "fields": "product_name,brands,categories_tags,ingredients_text,labels_tags,price,url,code,countries_tags",
        }
        try:
            resp = requests.get(OBF_SEARCH_URL, params=params, headers=self.HEADERS, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            products = []
            for p in data.get("products", []):
                product = self._parse_product(p, category)
                if product:
                    products.append(product)
            return products
        except Exception as e:
            print(f"[MarketScanner] Open Beauty Facts error: {e}")
            return []

    def get_by_barcode(self, barcode: str) -> Optional[MarketProduct]:
        """Fetch a specific product by barcode."""
        try:
            resp = requests.get(OBF_PRODUCT_URL.format(barcode=barcode),
                                headers=self.HEADERS, timeout=10)
            resp.raise_for_status()
            data = resp.json()
            if data.get("status") == 1:
                return self._parse_product(data.get("product", {}), "")
        except Exception as e:
            print(f"[MarketScanner] Barcode lookup error: {e}")
        return None

    def _parse_product(self, p: dict, category: str) -> Optional[MarketProduct]:
        name = p.get("product_name", "").strip()
        brand = p.get("brands", "").strip()
        if not name or not brand:
            return None

        inci_raw = p.get("ingredients_text", "") or ""
        inci_list = self._parse_inci(inci_raw)

        labels = p.get("labels_tags", [])
        certifications = [
            l.replace("en:", "").replace("-", " ").title()
            for l in labels if any(c in l for c in ["organic", "fair-trade", "cosmos", "vegan", "ecocert"])
        ]

        categories = p.get("categories_tags", [])
        claims = self._infer_claims(labels, categories, name)

        return MarketProduct(
            product_name=name,
            brand=brand,
            category=category,
            inci_list=inci_list,
            claims=claims,
            certifications=certifications,
            price_usd=None,
            retailer=None,
            source="open_beauty_facts",
            barcode=p.get("code"),
            country=(p.get("countries_tags") or [""])[0].replace("en:", ""),
            url=p.get("url"),
            raw_data={},
        )

    def _parse_inci(self, raw: str) -> list[str]:
        """Extract INCI names from ingredient text."""
        if not raw:
            return []
        # Remove percentages, asterisks, footnotes
        import re
        cleaned = re.sub(r'\*+[^,]*', '', raw)
        cleaned = re.sub(r'\([^)]*\)', '', cleaned)
        cleaned = re.sub(r'\d+\.?\d*\s*%', '', cleaned)
        parts = [p.strip().rstrip('.').strip() for p in cleaned.split(',')]
        return [p for p in parts if len(p) > 2][:40]

    def _infer_claims(self, labels: list, categories: list, name: str) -> list[str]:
        claims = []
        name_lower = name.lower()
        label_str = " ".join(labels).lower()
        cat_str = " ".join(categories).lower()
        combined = f"{name_lower} {label_str} {cat_str}"

        claim_map = {
            "hydrating": ["hydrat", "moistur", "moisture"],
            "anti-aging": ["anti-aging", "anti-wrinkle", "retinol", "peptide"],
            "brightening": ["brighten", "vitamin c", "niacinamide", "glow"],
            "clean label": ["clean", "natural", "organic"],
            "vegan": ["vegan"],
            "fragrance-free": ["fragrance-free", "unscented"],
            "reef-safe": ["reef-safe", "reef safe"],
            "SPF / sun protection": ["spf", "sunscreen", "sun protect"],
            "sensitive skin": ["sensitive", "gentle", "hypoallergenic"],
            "brightening": ["brightening", "radiance", "luminous"],
        }
        for claim, keywords in claim_map.items():
            if any(kw in combined for kw in keywords):
                claims.append(claim)
        return list(set(claims))


# ---------------------------------------------------------------------------
# Trend tracker (Google Trends via pytrends)
# ---------------------------------------------------------------------------

class TrendTracker:
    """
    Tracks ingredient and claim search trends via Google Trends.
    Requires: pip install pytrends
    """

    def get_trends(self, keywords: list[str], timeframe: str = "today 12-m") -> list[TrendSignal]:
        try:
            from pytrends.request import TrendReq
            pytrends = TrendReq(hl="en-US", tz=360)
            signals = []

            # Batch in groups of 5 (Google Trends limit)
            for i in range(0, len(keywords), 5):
                batch = keywords[i:i+5]
                pytrends.build_payload(batch, timeframe=timeframe, geo="US")
                data = pytrends.interest_over_time()
                time.sleep(1)  # polite rate limiting

                for kw in batch:
                    if kw in data.columns:
                        series = data[kw]
                        avg = series.mean()
                        recent = series.tail(4).mean()
                        older = series.head(4).mean()
                        direction = "rising" if recent > older * 1.1 else "declining" if recent < older * 0.9 else "stable"

                        related = []
                        try:
                            related_data = pytrends.related_queries()
                            top = related_data.get(kw, {}).get("top")
                            if top is not None and not top.empty:
                                related = top["query"].head(5).tolist()
                        except Exception:
                            pass

                        signals.append(TrendSignal(
                            keyword=kw,
                            trend_score=int(avg),
                            direction=direction,
                            related_queries=related,
                        ))
                    else:
                        signals.append(TrendSignal(keyword=kw, trend_score=0, direction="no data"))

            return signals

        except ImportError:
            print("[TrendTracker] pytrends not installed: pip install pytrends")
            return self._mock_trends(keywords)
        except Exception as e:
            print(f"[TrendTracker] Error: {e} — using mock data")
            return self._mock_trends(keywords)

    def _mock_trends(self, keywords: list[str]) -> list[TrendSignal]:
        """Fallback mock trends when pytrends unavailable."""
        rising = {"niacinamide", "bakuchiol", "ceramide", "centella", "peptide", "squalane", "postbiotic"}
        declining = {"parabens", "mineral oil", "fragrance", "alcohol denat"}
        signals = []
        for kw in keywords:
            kw_lower = kw.lower()
            if any(r in kw_lower for r in rising):
                signals.append(TrendSignal(kw, random.randint(55, 90), "rising"))
            elif any(d in kw_lower for d in declining):
                signals.append(TrendSignal(kw, random.randint(10, 35), "declining"))
            else:
                signals.append(TrendSignal(kw, random.randint(30, 60), "stable"))
        return signals


# ---------------------------------------------------------------------------
# Market Scanner — orchestrates both
# ---------------------------------------------------------------------------

import random
from collections import Counter
from datetime import datetime


class MarketScanner:

    def __init__(self, cache_dir: str = "data/market_cache"):
        self.obf = OpenBeautyFactsClient()
        self.trends = TrendTracker()
        self.cache_dir = cache_dir
        os.makedirs(cache_dir, exist_ok=True)

    def scan(
        self,
        category: str,
        track_ingredients: list[str] = None,
        max_products: int = 20,
        use_cache: bool = True,
    ) -> MarketSnapshot:
        """
        Run a full market scan for a product category.

        Args:
            category:          e.g. "face moisturizer", "body lotion", "serum"
            track_ingredients: specific ingredients to trend-track
            max_products:      max products to pull from Open Beauty Facts
            use_cache:         use cached scan if available (refreshes after 7 days)
        """
        cache_path = Path(self.cache_dir) / f"{category.replace(' ', '_')}.json"

        if use_cache and cache_path.exists():
            age_days = (datetime.utcnow().timestamp() - cache_path.stat().st_mtime) / 86400
            if age_days < 7:
                print(f"[MarketScanner] Using cached scan ({age_days:.1f} days old)")
                with open(cache_path) as f:
                    data = json.load(f)
                return self._dict_to_snapshot(data)

        print(f"[MarketScanner] Scanning market for: {category}")
        products = self.obf.search_by_category(category, max_results=max_products)
        print(f"[MarketScanner] Found {len(products)} products")

        # Aggregate ingredient and claim frequency
        all_inci = []
        all_claims = []
        for p in products:
            all_inci.extend([i.upper() for i in p.inci_list])
            all_claims.extend(p.claims)

        top_ingredients = Counter(all_inci).most_common(20)
        top_claims = Counter(all_claims).most_common(10)

        # Trend data
        trend_keywords = track_ingredients or [i for i, _ in top_ingredients[:10]]
        trend_signals = self.trends.get_trends(trend_keywords[:10])

        snapshot = MarketSnapshot(
            category=category,
            query_date=datetime.utcnow().isoformat(),
            products=products,
            trends=trend_signals,
            top_ingredients=top_ingredients,
            top_claims=top_claims,
        )

        # Cache it
        with open(cache_path, "w") as f:
            json.dump(snapshot.to_dict(), f, indent=2)

        return snapshot

    def _dict_to_snapshot(self, data: dict) -> MarketSnapshot:
        products = [
            MarketProduct(**{k: v for k, v in p.items() if k != "raw_data"})
            for p in data.get("products", [])
        ]
        trends = [TrendSignal(**t) for t in data.get("trends", [])]
        return MarketSnapshot(
            category=data["category"],
            query_date=data["query_date"],
            products=products,
            trends=trends,
            top_ingredients=data.get("top_ingredients", []),
            top_claims=data.get("top_claims", []),
        )

    def print_snapshot(self, snapshot: MarketSnapshot):
        print(f"\n{'='*60}")
        print(f"MARKET SNAPSHOT: {snapshot.category.upper()}")
        print(f"Products analyzed: {len(snapshot.products)} | Date: {snapshot.query_date[:10]}")
        print(f"{'='*60}")

        print(f"\n  TOP INGREDIENTS IN MARKET:")
        for inci, count in snapshot.top_ingredients[:12]:
            bar = "█" * min(count, 20)
            print(f"  {inci:<40} {count:>3}  {bar}")

        print(f"\n  TOP CLAIMS IN MARKET:")
        for claim, count in snapshot.top_claims[:8]:
            print(f"  {claim:<30} {count} products")

        print(f"\n  INGREDIENT TRENDS:")
        direction_icons = {"rising": "↑", "stable": "→", "declining": "↓", "no data": "?"}
        for t in snapshot.trends:
            icon = direction_icons.get(t.direction, "?")
            print(f"  {icon} {t.keyword:<35} score: {t.trend_score}/100  [{t.direction}]")
        print()


# ---------------------------------------------------------------------------
# Example
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    scanner = MarketScanner()
    snapshot = scanner.scan(
        category="face moisturizer",
        track_ingredients=["niacinamide", "hyaluronic acid", "shea butter", "retinol", "bakuchiol", "ceramide"],
        max_products=20,
    )
    scanner.print_snapshot(snapshot)
