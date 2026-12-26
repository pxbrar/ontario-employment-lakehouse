"""Data-quality rules, as Lakeflow expectations.

Each rule is a name and a SQL condition that must be true for a good row. They
are grouped by what happens when a row breaks the rule:

    fail  stop the update        the table would be wrong or unsafe to publish
    drop  remove the row         the row is unusable, the rest is fine
    warn  keep the row and count known defects in the source that we track

Every condition is written so it is never NULL, so a missing value cannot slip
through as 'not false'. The tests check that.
"""
from utilities import reference as ref


def _in(values) -> str:
    return "(" + ", ".join("'" + v.replace("'", "''") + "'" for v in values) + ")"


BRONZE = {
    "warn": {
        "source_file_recorded": "_source_file IS NOT NULL AND _source_file_modified_at IS NOT NULL",
        # Auto Loader runs in 'rescue' mode: a column it has not seen before lands
        # in _rescued_data. A renamed column in next year's file shows up here.
        "no_unexpected_columns": "_rescued_data IS NULL",
    }
}

ES_OUTCOME_COUNT = {
    "fail": {
        "site_id_present": "sds_id IS NOT NULL",
        # The ministry suppresses counts of 5 or less. A published 1 to 5 means the
        # file leaked a small count, and nothing downstream should be built on it.
        "no_small_counts_published": (
            f"client_count IS NULL OR client_count = 0 OR client_count >= {ref.SMALLEST_PUBLISHABLE_COUNT}"
        ),
    },
    "drop": {
        "recognised_cell": "suppression IN ('none', 'primary', 'secondary')",
    },
    "warn": {
        "fiscal_year_recognised": "fiscal_year IS NOT NULL",
        "known_client_group": "client_group IS NOT NULL AND client_group IN ('ALL', 'OW', 'ODSP')",
        "known_measure": "timepoint IS NOT NULL AND outcome IS NOT NULL",
    },
}

ES_SITE = {
    "fail": {
        "site_id_present": "sds_id IS NOT NULL",
    },
    "warn": {
        "fiscal_year_recognised": "fiscal_year IS NOT NULL",
        "site_id_format": "sds_id IS NOT NULL AND sds_id RLIKE '^[0-9]{4}[A-Z]$'",
        "provider_matches_site": "sp_id IS NOT NULL AND sds_id IS NOT NULL AND sp_id = substr(sds_id, 1, 4)",
        "site_name_present": "site_name IS NOT NULL",
        "known_sector": f"NOT in_outcomes OR (sector IS NOT NULL AND sector IN {_in(ref.SECTORS)})",
        "known_catchment_area": (
            f"catchment_area IS NOT NULL AND catchment_area IN {_in(ref.CATCHMENT_TO_ECONOMIC_REGION)}"
        ),
        "economic_region_mapped": "economic_region_code IS NOT NULL",
        "has_outcomes": "in_outcomes",
        "has_financials": "in_financials",
        "valid_postal_code": "NOT in_financials OR postal_code IS NOT NULL",
    },
}

ES_FUNDING = {
    "fail": {
        "site_id_present": "sds_id IS NOT NULL",
    },
    "warn": {
        "fiscal_year_recognised": "fiscal_year IS NOT NULL",
        "known_budget_line": "budget_line_code IS NOT NULL",
        "amounts_not_negative": "coalesce(allocation, 0) >= 0 AND coalesce(approved_expenditure, 0) >= 0",
        "expenditure_recorded": "approved_expenditure IS NOT NULL",
        "expenditure_within_allocation": (
            "allocation IS NULL OR approved_expenditure IS NULL OR approved_expenditure <= allocation"
        ),
    },
}

LFS_REGION_MONTH = {
    "fail": {
        "valid_month": "ref_month IS NOT NULL",
    },
    "warn": {
        "known_geography": (
            f"geo_code IS NOT NULL AND geo_code IN {_in([ref.PROVINCE_CODE, *ref.ECONOMIC_REGIONS])}"
        ),
        "known_unit": "unit IS NOT NULL",
        "estimate_present": "estimate IS NOT NULL",
        "rate_between_0_and_100": (
            "unit IS NULL OR unit <> 'percent' OR estimate IS NULL OR estimate BETWEEN 0 AND 100"
        ),
        "standard_error_not_negative": "coalesce(standard_error, 0) >= 0",
    },
}
