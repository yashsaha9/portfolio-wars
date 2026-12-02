
INDUSTRY_TO_SEGMENT = {
    "Automobile and Auto Components": "Automobiles",
    "Capital Goods": "Industrials",
    "Chemicals": "Chemicals",
    "Construction": "Infrastructure",
    "Construction Materials": "Construction Materials",
    "Consumer Durables": "Consumer",
    "Consumer Services": "Consumer",
    "Diversified": "Diversified",
    "Fast Moving Consumer Goods": "Consumer",
    "Financial Services": "Financials",
    "Healthcare": "Healthcare",
    "Information Technology": "Technology",
    "Media Entertainment & Publication": "Media",
    "Metals & Mining": "Metals & Mining",
    "Oil Gas & Consumable Fuels": "Energy",
    "Power": "Utilities",
    "Realty": "Real Estate",
    "Services": "Services",
    "Telecommunication": "Telecom",
    "Textiles": "Textiles",
}


def classify_companies(df):
    """Assign every company to a crash segment."""

    df = df.copy()

    df["Crash Segment"] = df["Industry"].map(
        INDUSTRY_TO_SEGMENT
    )

    missing = df[df["Crash Segment"].isna()]

    if not missing.empty:
        industries = missing["Industry"].unique().tolist()
        raise ValueError(
            f"Unclassified industries found: {industries}"
        )

    return df
