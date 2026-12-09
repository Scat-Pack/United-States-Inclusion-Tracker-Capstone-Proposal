"""Load the raw source files into the SQLite database (see design doc, M1)."""

# Mastercard Inclusive Growth Score export (data/raw/igs_ga_2024.xlsx).
# Headers checked against the Georgia 2024 export on Dec 9, 2026.
# The export already uses 2020 tract boundaries, so it joins to
# CDC PLACES on the tract code directly.
MASTERCARD_SHEET = "Compared to USA"
MASTERCARD_HEADER_ROW = 1  # 0-based; row 0 holds the group labels
MASTERCARD_TRACT_COLUMN = "Census Tract FIPS code"

# key = our measure code, value = exact export header (underlying value,
# not the percentile score)
MASTERCARD_COLUMNS = {
    "insurance": "Health Insurance Coverage Tract, %",
    "affordable_housing": "Affordable Housing Tract, %",
    "park_land": "Acres of Park Land Tract, %",
    "internet_access": "Internet Access Tract, %",
    "travel_time": "Travel Time to Work Tract, %",
    "income_growth": "Personal Income Tract, %",
    "gini": "Gini Coefficient Tract",
    "female_above_poverty": "Female Above Poverty Tract, %",
}
