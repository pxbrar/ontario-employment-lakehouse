"""The data dictionary: every column of every silver and gold table.

This file is the single place a column is described. It is used three ways:

  * as the declared schema of each table, so the description becomes the column
    comment in Unity Catalog and shows in Catalog Explorer
  * as the rows of gold.data_dictionary, so the dictionary can be queried
  * by the tests, which fail if a table gains, loses or retypes a column without
    this file being updated

Bronze tables are not listed. Their columns are the publishers own columns, kept
as text, and are defined in the technical dictionaries stored in the landing
volume under reference/.
"""

SOURCE_FILE = ("_source_file", "string", "Path of the landing file this row was read from.")
SOURCE_FILE_TIME = ("_source_file_modified_at", "timestamp", "When that landing file was last modified. The newest file wins.")

TABLES = {
    "silver.es_site": (
        "One row per fiscal year and Employment Service delivery site: provider, sector, ministry catchment "
        "area and the Statistics Canada economic region it maps to."
    ),
    "silver.es_outcome_count": (
        "Client counts by site, client group (ALL, OW, ODSP), timepoint and outcome. client_count is NULL where "
        "the ministry suppressed the cell and suppression says why. Counts are closed service plans."
    ),
    "silver.es_funding": (
        "Allocation and ministry-approved expenditure in dollars by site and budget line. Unused lines are left out."
    ),
    "silver.lfs_region_month": (
        "Labour force characteristics for Ontario and its 11 economic regions by month: estimate and standard "
        "errors. Three-month moving average ending in ref_month, not seasonally adjusted. Latest revision only."
    ),
    "gold.site_performance": (
        "One row per fiscal year and site: clients served, outcomes at exit and three months, funding and cost, "
        "and the labour market in the site region. A rate is NULL when a count it needs was suppressed."
    ),
    "gold.region_month": (
        "One row per month and geography (Ontario and 11 economic regions) with each labour force characteristic "
        "in its own column. Three-month moving averages, not seasonally adjusted."
    ),
    "gold.region_fiscal_year": (
        "Employment Service sites rolled up to economic region and fiscal year, beside the regional labour market. "
        "Rates use only sites where both parts were published; the site counts show the coverage."
    ),
    "gold.region_month_features": (
        "Feature table for the unemployment forecast: one row per economic region and month, keyed on both. Every "
        "value is known at the end of ref_month, so a model trained on it cannot see the future."
    ),
    "gold.data_dictionary": "One row per column of every silver and gold table, with its type and meaning.",
}

# Primary keys. A table with a primary key in Unity Catalog can be used as a
# feature table; TIMESERIES marks the column that orders the rows in time.
KEYS = {
    "gold.region_month_features": {"name": "region_month_features_pk", "columns": ["geo_code", "ref_month"], "timeseries": "ref_month"},
}

COLUMNS = {
    "silver.es_site": [
        ("fiscal_year", "string", "Ontario fiscal year (1 April to 31 March), written like 2022-23."),
        ("sds_id", "string", "Service delivery site identifier assigned by the ministry: four digits and a letter."),
        ("sp_id", "string", "Service provider identifier. The first four characters of sds_id."),
        ("site_name", "string", "Site name, trimmed, with lost accents and dashes restored for five sites."),
        ("provider_name", "string", "Organization that holds the funding agreement. NULL when the site has no financial record."),
        ("sector", "string", "Kind of organization, as published: not for profit, college, private, school board, municipal or band."),
        ("catchment_area", "string", "One of the 15 ministry catchment areas for Employment Services Transformation, English name."),
        ("est_phase", "string", "Rollout phase of Employment Services Transformation for the catchment area: prototype, phase_1, phase_2 or phase_3."),
        ("economic_region_code", "string", "Statistics Canada economic region code (four digits starting 35) the site is mapped to."),
        ("economic_region", "string", "Name of that economic region."),
        ("economic_region_basis", "string", "How the region was chosen: city (Burlington override) or catchment_area."),
        ("eo_region", "string", "Employment Ontario region the site reports to."),
        ("local_office", "string", "Ministry local office that manages the provider."),
        ("address", "string", "Street address, with export artifacts removed."),
        ("city", "string", "City, upper case as published."),
        ("postal_code", "string", "Six-character postal code. NULL when the published value is not a valid Ontario code."),
        ("in_outcomes", "boolean", "True when the site appears in the client outcomes dataset for the year."),
        ("in_financials", "boolean", "True when the site appears in the financial dataset for the year."),
    ],
    "silver.es_outcome_count": [
        ("fiscal_year", "string", "Ontario fiscal year (1 April to 31 March), written like 2022-23."),
        ("program", "string", "Employment Ontario program code. ES is Employment Service."),
        ("sds_id", "string", "Service delivery site identifier."),
        ("client_group", "string", "ALL for every assisted client, OW or ODSP for clients who reported that income source."),
        ("timepoint", "string", "service (clients served), exit (when the service plan closed) or three_month (follow-up)."),
        ("outcome", "string", "assisted, employed, training_education, unemployed, other, unknown or not_recorded."),
        ("client_count", "int", "Number of closed service plans. NULL when the cell was suppressed. Never imputed."),
        ("suppression", "string", "none, primary (count of 5 or less) or secondary (hidden so a primary cell cannot be derived)."),
        ("published_value", "string", "The cell exactly as published, including the markers x and SP."),
        ("source_column", "string", "Column of the published file the cell came from."),
        SOURCE_FILE,
        SOURCE_FILE_TIME,
    ],
    "silver.es_funding": [
        ("fiscal_year", "string", "Ontario fiscal year (1 April to 31 March), written like 2022-23."),
        ("program", "string", "Employment Ontario program code. ES is Employment Service."),
        ("sds_id", "string", "Service delivery site identifier."),
        ("budget_line_code", "string", "Short code: operating, employer_incentives, client_supports, field_support or other."),
        ("budget_line", "string", "Budget line as published."),
        ("allocation", "decimal(14,2)", "Dollars allocated in the original contract for the year."),
        ("approved_expenditure", "decimal(14,2)", "Dollars of expenditure approved by the ministry. NULL when none was recorded."),
        SOURCE_FILE,
        SOURCE_FILE_TIME,
    ],
    "silver.lfs_region_month": [
        ("ref_month", "date", "First day of the reference month. The figure is the average of this month and the two before it."),
        ("window_start_month", "date", "First day of the first month in the three-month window."),
        ("geo_level", "string", "province or economic_region."),
        ("geo_code", "string", "35 for Ontario, or the four-digit economic region code."),
        ("geo_name", "string", "Geography name without the province suffix."),
        ("characteristic", "string", "Labour force characteristic, for example unemployment_rate or employment."),
        ("unit", "string", "percent or persons_thousands."),
        ("estimate", "double", "Published estimate."),
        ("standard_error", "double", "Standard error of the estimate, as published. Not published for population."),
        ("standard_error_yoy_change", "double", "Standard error of the year-over-year change, as published."),
        SOURCE_FILE,
        SOURCE_FILE_TIME,
    ],
    "gold.site_performance": [
        ("fiscal_year", "string", "Ontario fiscal year (1 April to 31 March), written like 2022-23."),
        ("sds_id", "string", "Service delivery site identifier."),
        ("site_name", "string", "Name of the service delivery site."),
        ("sp_id", "string", "Service provider identifier."),
        ("provider_name", "string", "Organization that holds the funding agreement."),
        ("sector", "string", "Kind of organization, as published."),
        ("catchment_area", "string", "Ministry catchment area."),
        ("est_phase", "string", "Rollout phase of Employment Services Transformation for the catchment area: prototype, phase_1, phase_2 or phase_3."),
        ("economic_region_code", "string", "Statistics Canada economic region code."),
        ("economic_region", "string", "Statistics Canada economic region name."),
        ("eo_region", "string", "Employment Ontario region."),
        ("local_office", "string", "Ministry local office."),
        ("city", "string", "City, upper case as published."),
        ("assisted_clients", "int", "Assisted-services clients whose service plan closed in the year. Closed plans, not unique people."),
        ("employed_at_exit", "int", "Clients employed when the plan closed."),
        ("in_training_or_education_at_exit", "int", "Clients in training or education when the plan closed."),
        ("unemployed_at_exit", "int", "Clients unemployed when the plan closed."),
        ("employment_rate_at_exit", "double", "employed_at_exit divided by assisted_clients. NULL if either was suppressed."),
        ("employed_or_training_rate_at_exit", "double", "Employed or in training or education at exit, divided by assisted_clients."),
        ("employed_at_3_months", "int", "Clients employed three months after the plan closed."),
        ("with_known_outcome_at_3_months", "int", "Assisted clients minus those with an unknown or unrecorded outcome at three months."),
        ("follow_up_rate_at_3_months", "double", "Share of assisted clients with a known outcome at three months."),
        ("employment_rate_at_3_months", "double", "employed_at_3_months divided by with_known_outcome_at_3_months."),
        ("ontario_works_clients", "int", "Assisted clients who reported Ontario Works as their income source."),
        ("odsp_clients", "int", "Assisted clients who reported the Ontario Disability Support Program as their income source."),
        ("social_assistance_share", "double", "Ontario Works plus ODSP clients over assisted clients. A lower bound: about half of clients reported no income source."),
        ("allocation", "decimal(16,2)", "Dollars allocated across all budget lines."),
        ("approved_expenditure", "decimal(16,2)", "Dollars of ministry-approved expenditure across all budget lines."),
        ("operating_allocation", "decimal(16,2)", "Dollars allocated to operating funds."),
        ("employer_incentives_allocation", "decimal(16,2)", "Dollars allocated to employment and training incentives for employers."),
        ("client_supports_allocation", "decimal(16,2)", "Dollars allocated to employment and training supports for clients."),
        ("spend_rate", "double", "approved_expenditure divided by allocation."),
        ("cost_per_assisted_client", "decimal(14,2)", "approved_expenditure divided by assisted_clients, in dollars. Compare within est_phase: York, Halton and Stratford-Bruce show part-year funding in 2022-23."),
        ("cost_per_client_employed_at_exit", "decimal(14,2)", "approved_expenditure divided by employed_at_exit, in dollars. Same caution as cost_per_assisted_client."),
        ("implied_client_target", "int", "Client target worked back from the flow-through allocations (190 and 10 dollars per client). Derived, not the contracted target."),
        ("implied_target_basis", "string", "flow_through_lines_agree, flow_through_lines_disagree (no target given) or no_financial_record."),
        ("implied_target_attainment", "double", "assisted_clients divided by implied_client_target."),
        ("region_unemployment_rate", "double", "Mean unemployment rate in the site economic region over the fiscal year, percent."),
        ("region_employment_rate", "double", "Mean employment rate in the site economic region over the fiscal year, percent."),
        ("region_participation_rate", "double", "Mean participation rate in the site economic region over the fiscal year, percent."),
        ("suppressed_cells", "int", "How many of the 13 published counts for the site were suppressed."),
        ("exit_cells_published", "int", "How many of the six exit outcomes were published. Six means the row can be checked against assisted_clients."),
        ("exit_total_published", "int", "Sum of the published exit outcomes."),
        ("in_outcomes", "boolean", "True when the site appears in the client outcomes dataset for the year."),
        ("in_financials", "boolean", "True when the site appears in the financial dataset for the year."),
    ],
    "gold.region_month": [
        ("ref_month", "date", "First day of the reference month. Each figure is the average of this month and the two before it."),
        ("window_start_month", "date", "First day of the first month in the three-month window."),
        ("fiscal_year", "string", "Ontario fiscal year the reference month falls in."),
        ("geo_level", "string", "province or economic_region."),
        ("geo_code", "string", "35 for Ontario, or the four-digit economic region code."),
        ("geo_name", "string", "Geography name."),
        ("unemployment_rate", "double", "Unemployed as a percentage of the labour force."),
        ("unemployment_rate_standard_error", "double", "Standard error of the unemployment rate, in percentage points."),
        ("unemployment_rate_year_ago", "double", "Unemployment rate for the same month one year earlier."),
        ("unemployment_rate_change_from_year_ago", "double", "Change in the unemployment rate from a year earlier, in percentage points."),
        ("employment_rate", "double", "Employed as a percentage of the population aged 15 and over."),
        ("employment_rate_standard_error", "double", "Standard error of the employment rate, in percentage points."),
        ("participation_rate", "double", "Labour force as a percentage of the population aged 15 and over."),
        ("participation_rate_standard_error", "double", "Standard error of the participation rate, in percentage points."),
        ("population_thousands", "double", "Population aged 15 and over, thousands."),
        ("labour_force_thousands", "double", "Labour force, thousands."),
        ("employment_thousands", "double", "Employed people, thousands."),
        ("full_time_employment_thousands", "double", "People employed full time, thousands."),
        ("part_time_employment_thousands", "double", "People employed part time, thousands."),
        ("unemployment_thousands", "double", "Unemployed people, thousands."),
        ("not_in_labour_force_thousands", "double", "People not in the labour force, thousands."),
    ],
    "gold.region_fiscal_year": [
        ("fiscal_year", "string", "Ontario fiscal year (1 April to 31 March), written like 2022-23."),
        ("economic_region_code", "string", "Statistics Canada economic region code."),
        ("economic_region", "string", "Statistics Canada economic region name."),
        ("sites", "int", "Employment Service delivery sites mapped to the region."),
        ("sites_with_published_clients", "int", "Sites whose assisted client count was published."),
        ("sites_with_financials", "int", "Sites with a financial record."),
        ("assisted_clients", "int", "Assisted clients, summed over sites where the count was published."),
        ("employed_at_exit", "int", "Clients employed at exit, summed over sites where both counts were published."),
        ("employment_rate_at_exit", "double", "Employed at exit over assisted clients, using only sites where both were published."),
        ("allocation", "decimal(16,2)", "Dollars allocated to sites in the region."),
        ("approved_expenditure", "decimal(16,2)", "Dollars of ministry-approved expenditure at sites in the region."),
        ("cost_per_assisted_client", "decimal(14,2)", "Approved expenditure over assisted clients, using only sites with both. Not comparable where a region includes York, Halton or Stratford-Bruce sites."),
        ("region_unemployment_rate", "double", "Mean unemployment rate in the region over the fiscal year, percent."),
        ("region_employment_rate", "double", "Mean employment rate in the region over the fiscal year, percent."),
        ("region_participation_rate", "double", "Mean participation rate in the region over the fiscal year, percent."),
    ],
    "gold.region_month_features": [
        ("geo_code", "string", "Four-digit economic region code. Part of the key."),
        ("ref_month", "date", "Origin month: the latest month whose figures are known. Part of the key."),
        ("geo_name", "string", "Economic region name."),
        ("target_month", "date", "The month being forecast: three months after ref_month."),
        ("target_month_of_year", "int", "Calendar month of the target, 1 to 12, so the model can learn the season."),
        ("unemployment_rate", "double", "Unemployment rate at ref_month, percent (three-month moving average)."),
        ("change_1_month", "double", "Change in the rate from one month earlier, percentage points."),
        ("change_3_months", "double", "Change in the rate from three months earlier, percentage points."),
        ("change_12_months", "double", "Change in the rate from twelve months earlier, percentage points."),
        ("seasonal_change_last_year", "double", "How the rate moved over the same three calendar months one year ago, percentage points."),
        ("gap_from_12_month_mean", "double", "Rate minus its own mean over the last twelve months. Positive means unusually high for the region."),
        ("gap_from_province", "double", "Rate minus the Ontario rate for the same month, percentage points."),
        ("province_change_3_months", "double", "Change in the Ontario rate from three months earlier, percentage points."),
        ("province_seasonal_change_last_year", "double", "How the Ontario rate moved over the same three calendar months one year ago."),
        ("participation_rate", "double", "Participation rate at ref_month, percent."),
        ("participation_change_12_months", "double", "Change in the participation rate from twelve months earlier, percentage points."),
        ("employment_rate_change_3_months", "double", "Change in the employment rate from three months earlier, percentage points."),
        ("unemployment_rate_standard_error", "double", "Standard error of the rate at ref_month: how noisy the region is."),
    ],
    "gold.data_dictionary": [
        ("layer", "string", "silver or gold."),
        ("table_name", "string", "Table name without the catalog."),
        ("table_description", "string", "What one row of the table is."),
        ("column_position", "int", "Position of the column in the table, starting at 1."),
        ("column_name", "string", "Column name."),
        ("data_type", "string", "Spark SQL data type."),
        ("description", "string", "What the column holds and how to read it."),
    ],
}


def ddl(table: str) -> str:
    """The table schema as SQL, with each description as the column comment and
    the primary key, if the table has one."""
    key = KEYS.get(table)
    key_columns = key["columns"] if key else []
    parts = [
        f"`{name}` {dtype.upper()}{' NOT NULL' if name in key_columns else ''} COMMENT '{text}'"
        for name, dtype, text in COLUMNS[table]
    ]
    if key:
        listed = ", ".join(f"{c} TIMESERIES" if c == key.get("timeseries") else c for c in key_columns)
        parts.append(f"CONSTRAINT {key['name']} PRIMARY KEY ({listed})")
    return ", ".join(parts)


def columns_ddl(table: str) -> str:
    """The same schema without the key constraint, for tools that only read columns."""
    return ddl(table).split(", CONSTRAINT ")[0]


def ordered(df, table: str):
    """Select exactly the documented columns, in the documented order."""
    return df.select(*[name for name, _dtype, _text in COLUMNS[table]])


def rows() -> list:
    """The dictionary as rows for gold.data_dictionary."""
    out = []
    for table, columns in COLUMNS.items():
        layer, name = table.split(".")
        for position, (column, dtype, text) in enumerate(columns, start=1):
            out.append((layer, name, TABLES[table], position, column, dtype, text))
    return out


def dictionary_frame(spark):
    schema = ", ".join(f"{name} {dtype}" for name, dtype, _text in COLUMNS["gold.data_dictionary"])
    return spark.createDataFrame(rows(), schema)
