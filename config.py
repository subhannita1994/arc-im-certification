# ---------------------------------------------------------------------------
# config.py — centralised constants for the ARC IM Certification POC
# ---------------------------------------------------------------------------
# ---- SQL Warehouse ID (find in SQL Warehouses → Connection details) ----
SQL_WAREHOUSE_ID = "cd3b290bff658fa3"
# ---- Catalog / Schema / Table locations ----
GOVERNANCE_CATALOG = "users"
GOVERNANCE_SCHEMA = "subhannita_sarcar"
REQUESTS_TABLE = f"{GOVERNANCE_CATALOG}.{GOVERNANCE_SCHEMA}.certification_requests"
NOTIFICATIONS_TABLE = f"{GOVERNANCE_CATALOG}.{GOVERNANCE_SCHEMA}.certification_notifications"

# ---- Hardcoded IM approver list (replace with UC group lookup later) ----
APPROVER_EMAILS: list[str] = [
    "subhannita.sarcar@databricks.com",
    # Add additional approver emails here for the POC
]

# ---- Unity Catalog tag keys ----
TAG_CERTIFICATION_STATUS = "certification_status"
TAG_DATA_SOURCE = "data_source"
TAG_REFRESH_CADENCE = "refresh_cadence"
TAG_DATA_OWNER_NAME = "data_owner_name"
TAG_DATA_OWNER_EMAIL = "data_owner_email"
TAG_PII_CLASSIFICATION = "pii_classification"
TAG_INTENDED_CONSUMERS = "intended_consumers"
TAG_BUSINESS_CRITICALITY = "business_criticality"
TAG_RETENTION_POLICY = "retention_policy"
TAG_QUALITY_NOTES = "quality_notes"
TAG_CERTIFIED_ON = "certified_on"

# ---- Allowed enum values for drop-down fields ----
REFRESH_CADENCE_OPTIONS = [
    "real_time", "hourly", "daily", "weekly", "monthly", "ad_hoc",
]

PII_CLASSIFICATION_OPTIONS = ["none", "low", "medium", "high"]

BUSINESS_CRITICALITY_OPTIONS = ["low", "medium", "high", "critical"]

# ---- Certification status values ----
STATUS_PENDING = "pending_certification"
STATUS_CERTIFIED = "certified"
STATUS_REJECTED = "rejected"
