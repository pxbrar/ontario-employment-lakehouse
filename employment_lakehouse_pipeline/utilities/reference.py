"""Reference data kept by hand.

Small lookups that are not in any source file. Each one says where it comes from,
because a hand-kept list is only trustworthy if someone can check it.
"""

# The 13 count columns in the client outcomes tables, as (timepoint, outcome).
# Grouping follows the ministry's contextual documentation for the dataset.
OUTCOME_COLUMNS = {
    "num_assist": ("service", "assisted"),
    "out_exit_sum_emp": ("exit", "employed"),
    "out_exit_sum_te": ("exit", "training_education"),
    "out_exit_unemp": ("exit", "unemployed"),
    "out_exit_sum_oth": ("exit", "other"),
    "out_exit_unkn": ("exit", "unknown"),
    "out_exit_null": ("exit", "not_recorded"),
    "out_3_sum_emp": ("three_month", "employed"),
    "out_3_sum_te": ("three_month", "training_education"),
    "out_3_unemp": ("three_month", "unemployed"),
    "out_3_sum_oth": ("three_month", "other"),
    "out_3_unkn": ("three_month", "unknown"),
    "out_3_null": ("three_month", "not_recorded"),
}

# Suppression markers, from the same documentation: values of 5 or less are
# published as 'x'; where only one value in a row or column is suppressed, the
# next-smallest value above zero is published as 'SP'.
SUPPRESSION_MARKERS = {"x": "primary", "SP": "secondary"}
SMALLEST_PUBLISHABLE_COUNT = 6

SECTORS = [
    "Not For Profit Agency",
    "College",
    "Private for Profit",
    "School Board",
    "Municipal Government",
    "Indian Band",  # the source's own label; kept as published
]

BUDGET_LINES = {
    "Operating Funds": "operating",
    "Employment and Training Incentives for Employers": "employer_incentives",
    "Employment and Training Supports for Clients/Participants": "client_supports",
    "Field Support": "field_support",
    "Other Funding 5": "other",
}

# Statistics Canada economic regions in Ontario (Standard Geographical
# Classification codes, as carried in table 14-10-0462-01).
ECONOMIC_REGIONS = {
    "3510": "Ottawa",
    "3515": "Kingston-Pembroke",
    "3520": "Muskoka-Kawarthas",
    "3530": "Toronto",
    "3540": "Kitchener-Waterloo-Barrie",
    "3550": "Hamilton-Niagara Peninsula",
    "3560": "London",
    "3570": "Windsor-Sarnia",
    "3580": "Stratford-Bruce Peninsula",
    "3590": "Northeast",
    "3595": "Northwest",
}
PROVINCE_CODE = "35"

# Ministry catchment area -> economic region. Eleven catchment areas carry the
# name of an economic region. Durham, York, Halton and Peel sit inside the
# Toronto economic region.
CATCHMENT_TO_ECONOMIC_REGION = {
    "Toronto": "3530",
    "Durham": "3530",
    "York": "3530",
    "Halton": "3530",
    "Peel": "3530",
    "Ottawa": "3510",
    "Kingston-Pembroke": "3515",
    "Muskoka-Kawarthas": "3520",
    "Kitchener-Waterloo-Barrie": "3540",
    "Hamilton-Niagara Peninsula": "3550",
    "London": "3560",
    "Windsor-Sarnia": "3570",
    "Stratford-Bruce Peninsula": "3580",
    "Northeast": "3590",
    "Northwest": "3595",
}

# Rollout phase of Employment Services Transformation (now Integrated Employment
# Services) for each catchment area. Source: the ministry's province-wide rollout
# table and Assistant Deputy Minister memos on the Employment Ontario Partners'
# Gateway (eopg.labour.gov.on.ca). The phase matters when reading 2022-23 figures:
# the prototype areas had already moved to the new model, and the Phase 1 areas
# were in their planning and transition period during the year.
EST_PHASE = {
    "Peel": "prototype",
    "Hamilton-Niagara Peninsula": "prototype",
    "Muskoka-Kawarthas": "prototype",
    "York": "phase_1",
    "Halton": "phase_1",
    "Stratford-Bruce Peninsula": "phase_1",
    "Kingston-Pembroke": "phase_1",
    "Durham": "phase_2",
    "London": "phase_2",
    "Windsor-Sarnia": "phase_2",
    "Kitchener-Waterloo-Barrie": "phase_2",
    "Ottawa": "phase_2",
    "Toronto": "phase_3",
    "Northeast": "phase_3",
    "Northwest": "phase_3",
}

# The one place the two geographies disagree: Statistics Canada puts the City of
# Burlington in Hamilton-Niagara Peninsula, while the ministry puts Burlington
# sites in the Halton catchment area.
CITY_ECONOMIC_REGION_OVERRIDES = {"BURLINGTON": "3550"}

# Names that lost accented letters or dashes in the published files. Restored by
# hand from the organizations' own names. Keyed by ID so the fix cannot drift.
SITE_NAME_CORRECTIONS = {
    "3007I": "YMCA of Greater Toronto - Pickering",
    "3714I": "Algonquin CAAT - Eganville",
    "3779A": "La Cité - Orleans - Centrum Blvd",
    "3779B": "La Cité - Casselman",
    "3947A": "La Clé de l'emploi / Employment Services - Penetanguishene",
}
PROVIDER_NAME_CORRECTIONS = {
    "3779": "La Cité collégiale",
    "4096": "Services d'employabilité ACFOMI Employment Services",
    "4099": "Centre de services à l'emploi de Prescott-Russell",
    "4118": "Collège Boréal d'arts appliqués et de technologie",
}
