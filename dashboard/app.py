"""
Formulation & COA Sourcing Dashboard
Personal Care — AI Formulation + Spec Compliance + Supply Chain

NOTE: All data shown is illustrative. Connect to live data via
spec JSON files and COA validation outputs in data/formulations/ and data/sourcing/

Run: streamlit run dashboard/app.py
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import random

st.set_page_config(
    page_title="Formulation & Sourcing Dashboard",
    page_icon="🧪",
    layout="wide",
)

# ---------------------------------------------------------------------------
# Mock data — replace with live reads from data/ directory
# ---------------------------------------------------------------------------

FORMULAS = [
    {"name": "Hydrating Face Moisturizer", "type": "Leave-On", "status": "Active", "ingredients": 12, "market": "US+EU"},
    {"name": "Gentle Foaming Cleanser",    "type": "Rinse-Off", "status": "In Development", "ingredients": 9, "market": "US"},
    {"name": "Nourishing Body Butter",     "type": "Leave-On", "status": "Active", "ingredients": 8, "market": "US+EU"},
    {"name": "Brightening Vitamin C Serum","type": "Leave-On", "status": "Active", "ingredients": 14, "market": "EU"},
    {"name": "Scalp Treatment Oil",        "type": "Leave-On", "status": "Review", "ingredients": 7, "market": "US"},
]

COA_DATA = [
    {"ingredient": "Shea Butter",           "supplier": "Nkemdirim Naturals",   "lot": "SB-2026-0441", "result": "PASS",      "purity": 99.2, "tpc": 40,   "certifications": "Organic, Fair Trade"},
    {"ingredient": "Argan Oil",             "supplier": "Atlas Botanicals",      "lot": "AO-2026-0122", "result": "PASS",      "purity": 98.8, "tpc": 22,   "certifications": "Organic"},
    {"ingredient": "Jasmine Absolute",      "supplier": "Givaudan India",        "lot": "JA-2026-0901", "result": "DEVIATION", "purity": 97.1, "tpc": 95,   "certifications": ""},
    {"ingredient": "Glycerin",              "supplier": "Brenntag NA",           "lot": "GL-2026-1100", "result": "PASS",      "purity": 99.7, "tpc": 10,   "certifications": "Cosmos"},
    {"ingredient": "Sodium Hyaluronate",    "supplier": "Bloomage Biotech",      "lot": "SH-2026-0288", "result": "PASS",      "purity": 98.5, "tpc": 30,   "certifications": ""},
    {"ingredient": "Cupuaçu Butter",        "supplier": "Amazônia Extracts",     "lot": "CB-2026-0055", "result": "FAIL",      "purity": 93.0, "tpc": 850,  "certifications": ""},
    {"ingredient": "Baobab Oil",            "supplier": "East Africa Botanicals","lot": "BO-2026-0312", "result": "PASS",      "purity": 99.0, "tpc": 18,   "certifications": "Fair Trade"},
    {"ingredient": "Phenoxyethanol",        "supplier": "Clariant",              "lot": "PE-2026-0671", "result": "PASS",      "purity": 99.9, "tpc": 5,    "certifications": ""},
]

PO_DATA = [
    {"po": "PO-20260401-A1B2C3", "ingredient": "Shea Butter",       "supplier": "Nkemdirim Naturals",   "qty_kg": 200, "total_usdc": 1700,  "status": "Escrow Released"},
    {"po": "PO-20260403-D4E5F6", "ingredient": "Argan Oil",         "supplier": "Atlas Botanicals",      "qty_kg": 50,  "total_usdc": 2100,  "status": "In Transit"},
    {"po": "PO-20260405-G7H8I9", "ingredient": "Sodium Hyaluronate","supplier": "Bloomage Biotech",      "qty_kg": 10,  "total_usdc": 3200,  "status": "Escrowed"},
    {"po": "PO-20260407-J0K1L2", "ingredient": "Baobab Oil",        "supplier": "East Africa Botanicals","qty_kg": 30,  "total_usdc": 1800,  "status": "Escrowed"},
]

# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

st.title("🧪 Formulation & Sourcing Dashboard")
st.caption("AI-powered formulation → COA validation → automated sourcing | Example data")

# ---------------------------------------------------------------------------
# KPIs
# ---------------------------------------------------------------------------

k1, k2, k3, k4, k5 = st.columns(5)

coa_df = pd.DataFrame(COA_DATA)
po_df = pd.DataFrame(PO_DATA)
pass_rate = len(coa_df[coa_df["result"] == "PASS"]) / len(coa_df) * 100

k1.metric("Active Formulas",   len([f for f in FORMULAS if f["status"] == "Active"]))
k2.metric("COA Pass Rate",     f"{pass_rate:.0f}%")
k3.metric("Pending Review",    len(coa_df[coa_df["result"] == "DEVIATION"]))
k4.metric("Failed COAs",       len(coa_df[coa_df["result"] == "FAIL"]))
k5.metric("Open POs (USDC)",   f"${po_df['total_usdc'].sum():,.0f}")

st.divider()

# ---------------------------------------------------------------------------
# COA Status + Formula Overview
# ---------------------------------------------------------------------------

col1, col2 = st.columns([3, 2])

with col1:
    st.subheader("COA Validation Status")

    result_colors = {"PASS": "#22c55e", "FAIL": "#ef4444", "DEVIATION": "#f59e0b"}

    def style_result(val):
        colors = {
            "PASS":      "background-color:#dcfce7; color:#166534; font-weight:bold",
            "FAIL":      "background-color:#fee2e2; color:#991b1b; font-weight:bold",
            "DEVIATION": "background-color:#fef3c7; color:#92400e; font-weight:bold",
        }
        return colors.get(val, "")

    display_cols = ["ingredient", "supplier", "lot", "result", "purity", "tpc", "certifications"]
    styled = coa_df[display_cols].style.applymap(style_result, subset=["result"])
    st.dataframe(styled, use_container_width=True, hide_index=True)

with col2:
    st.subheader("COA Result Breakdown")
    result_counts = coa_df["result"].value_counts().reset_index()
    result_counts.columns = ["Result", "Count"]
    fig = px.pie(result_counts, names="Result", values="Count",
                 color="Result",
                 color_discrete_map=result_colors,
                 hole=0.4)
    fig.update_layout(height=300, margin=dict(t=20, b=20))
    st.plotly_chart(fig, use_container_width=True)

# ---------------------------------------------------------------------------
# Sourcing Pipeline
# ---------------------------------------------------------------------------

st.subheader("Sourcing Pipeline — Active Purchase Orders")

po_status_colors = {
    "Escrow Released": "#22c55e",
    "In Transit":      "#3b82f6",
    "Escrowed":        "#f59e0b",
}

def style_po_status(val):
    base = {
        "Escrow Released": "background-color:#dcfce7; color:#166534",
        "In Transit":      "background-color:#dbeafe; color:#1e40af",
        "Escrowed":        "background-color:#fef3c7; color:#92400e",
    }
    return base.get(val, "")

styled_po = po_df.style.applymap(style_po_status, subset=["status"])
st.dataframe(styled_po, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# Active Formulas
# ---------------------------------------------------------------------------

st.divider()
st.subheader("Formula Registry")

formula_df = pd.DataFrame(FORMULAS)

def style_formula_status(val):
    return {
        "Active":         "background-color:#dcfce7; color:#166534",
        "In Development": "background-color:#dbeafe; color:#1e40af",
        "Review":         "background-color:#fef3c7; color:#92400e",
    }.get(val, "")

st.dataframe(
    formula_df.style.applymap(style_formula_status, subset=["status"]),
    use_container_width=True, hide_index=True
)

# ---------------------------------------------------------------------------
# Supplier COA Pass Rate
# ---------------------------------------------------------------------------

st.subheader("Supplier COA Performance")

supplier_results = coa_df.groupby("supplier")["result"].apply(
    lambda x: (x == "PASS").sum() / len(x) * 100
).reset_index()
supplier_results.columns = ["Supplier", "Pass Rate (%)"]
supplier_results = supplier_results.sort_values("Pass Rate (%)", ascending=True)

fig2 = px.bar(
    supplier_results, x="Pass Rate (%)", y="Supplier", orientation="h",
    color="Pass Rate (%)",
    color_continuous_scale=["#ef4444", "#f59e0b", "#22c55e"],
    range_color=[0, 100],
)
fig2.update_layout(height=300, margin=dict(t=10, b=10), coloraxis_showscale=False)
st.plotly_chart(fig2, use_container_width=True)

# ---------------------------------------------------------------------------
# Market vs R&D Comparison
# ---------------------------------------------------------------------------

st.divider()
st.subheader("Market vs R&D — Competitive Intelligence")
st.caption("Compare your in-development formulas against what's currently in market")

MARKET_DATA = {
    "Niacinamide":      {"market_freq": 18, "trend": "rising",   "trend_score": 82, "in_rd": True},
    "Hyaluronic Acid":  {"market_freq": 22, "trend": "rising",   "trend_score": 91, "in_rd": True},
    "Shea Butter":      {"market_freq": 14, "trend": "stable",   "trend_score": 55, "in_rd": True},
    "Retinol":          {"market_freq": 12, "trend": "stable",   "trend_score": 67, "in_rd": False},
    "Bakuchiol":        {"market_freq": 4,  "trend": "rising",   "trend_score": 74, "in_rd": True},
    "Ceramide":         {"market_freq": 16, "trend": "rising",   "trend_score": 78, "in_rd": False},
    "Squalane":         {"market_freq": 9,  "trend": "rising",   "trend_score": 69, "in_rd": True},
    "Argan Oil":        {"market_freq": 11, "trend": "stable",   "trend_score": 48, "in_rd": True},
    "Centella Asiatica":{"market_freq": 7,  "trend": "rising",   "trend_score": 71, "in_rd": False},
    "Peptides":         {"market_freq": 8,  "trend": "rising",   "trend_score": 76, "in_rd": False},
    "Mineral Oil":      {"market_freq": 15, "trend": "declining","trend_score": 22, "in_rd": False},
    "Parabens":         {"market_freq": 8,  "trend": "declining","trend_score": 14, "in_rd": False},
    "Fragrance":        {"market_freq": 19, "trend": "declining","trend_score": 31, "in_rd": False},
    "Vitamin C":        {"market_freq": 10, "trend": "stable",   "trend_score": 62, "in_rd": True},
    "Baobab Oil":       {"market_freq": 2,  "trend": "rising",   "trend_score": 44, "in_rd": True},
}

market_df = pd.DataFrame([
    {
        "Ingredient": k,
        "Market Frequency": v["market_freq"],
        "Trend": v["trend"],
        "Trend Score": v["trend_score"],
        "In R&D": "✓ Yes" if v["in_rd"] else "Not yet",
    }
    for k, v in MARKET_DATA.items()
]).sort_values("Market Frequency", ascending=False)

mc1, mc2 = st.columns([3, 2])

with mc1:
    def style_trend(val):
        return {
            "rising":   "color:#22c55e; font-weight:500",
            "stable":   "color:#94a3b8",
            "declining":"color:#ef4444",
        }.get(val, "")

    def style_rd(val):
        return "color:#22c55e; font-weight:500" if "Yes" in str(val) else "color:#64748b"

    st.dataframe(
        market_df.style
            .applymap(style_trend, subset=["Trend"])
            .applymap(style_rd, subset=["In R&D"]),
        use_container_width=True,
        hide_index=True,
    )

with mc2:
    # Bubble chart: market frequency vs trend score, colored by R&D status
    bubble_df = pd.DataFrame([
        {
            "Ingredient": k,
            "Market Frequency": v["market_freq"],
            "Trend Score": v["trend_score"],
            "R&D Status": "In R&D" if v["in_rd"] else "Not in R&D",
            "Trend": v["trend"],
        }
        for k, v in MARKET_DATA.items()
    ])
    fig_bubble = px.scatter(
        bubble_df,
        x="Market Frequency",
        y="Trend Score",
        color="R&D Status",
        text="Ingredient",
        size=[12] * len(bubble_df),
        color_discrete_map={"In R&D": "#22c55e", "Not in R&D": "#475569"},
        labels={"Market Frequency": "# Market Products", "Trend Score": "Google Trends Score"},
    )
    fig_bubble.update_traces(textposition="top center", textfont_size=9)
    fig_bubble.update_layout(height=380, margin=dict(t=20, b=20))

    # Quadrant annotations
    fig_bubble.add_hline(y=60, line_dash="dot", line_color="#334155", line_width=1)
    fig_bubble.add_vline(x=10, line_dash="dot", line_color="#334155", line_width=1)

    fig_bubble.add_annotation(x=2, y=95, text="White Space ★", showarrow=False,
                               font=dict(color="#f59e0b", size=10))
    fig_bubble.add_annotation(x=18, y=95, text="Trending + Common", showarrow=False,
                               font=dict(color="#94a3b8", size=10))
    fig_bubble.add_annotation(x=2, y=28, text="Niche / Declining", showarrow=False,
                               font=dict(color="#94a3b8", size=10))
    fig_bubble.add_annotation(x=18, y=28, text="Commodity", showarrow=False,
                               font=dict(color="#ef4444", size=10))

    st.plotly_chart(fig_bubble, use_container_width=True)

# Gap analysis
in_rd = [k for k, v in MARKET_DATA.items() if v["in_rd"]]
not_in_rd_rising = [k for k, v in MARKET_DATA.items() if not v["in_rd"] and v["trend"] == "rising"]
rd_declining = [k for k, v in MARKET_DATA.items() if v["in_rd"] and v["trend"] == "declining"]
white_space = [k for k, v in MARKET_DATA.items() if v["in_rd"] and v["market_freq"] <= 4]

ga1, ga2, ga3 = st.columns(3)

with ga1:
    st.markdown("**Rising trends not yet in R&D**")
    for i in not_in_rd_rising:
        st.markdown(f"↑ `{i}`")

with ga2:
    st.markdown("**R&D ingredients with white space**")
    for i in white_space:
        st.markdown(f"★ `{i}`")

with ga3:
    st.markdown("**R&D ingredients on declining trend**")
    for i in rd_declining:
        st.markdown(f"↓ `{i}`")

# ---------------------------------------------------------------------------
# Formulation Brief Generator (UI hook)
# ---------------------------------------------------------------------------

st.divider()
st.subheader("Generate New Formula")
st.caption("Connects to formulation_engine.py — requires ANTHROPIC_API_KEY")

with st.form("formula_brief"):
    fc1, fc2 = st.columns(2)
    product_type = fc1.selectbox("Product Type", ["face moisturizer", "body lotion", "cleanser", "serum", "hair oil", "body butter"])
    skin_type = fc2.selectbox("Skin Type", ["dry", "oily", "combination", "sensitive", "normal"])
    claims = st.multiselect("Key Claims", ["hydrating", "brightening", "anti-aging", "clean label", "vegan", "natural origin", "fragrance-free", "reef-safe"])
    avoid = st.multiselect("Avoid Ingredients", ["parabens", "silicones", "PEGs", "sulfates", "synthetic fragrance", "mineral oil"])
    market = st.selectbox("Regulatory Market", ["US", "EU", "US+EU", "Canada", "Global"])
    submitted = st.form_submit_button("Generate Formula")

if submitted:
    st.info("Formula generation requires `ANTHROPIC_API_KEY` — run `python src/competitive_analyzer.py` to generate a market-informed formula with full competitive analysis.")
