# ---------------------------------------------------------------------------
# setup.py — Run this notebook / script once to bootstrap the governance
#             schema and Delta queue tables in Unity Catalog.
#
# Usage (Databricks notebook):
#   %run ./setup
#
# Usage (dbx CLI or local with databricks-connect):
#   python setup.py
# ---------------------------------------------------------------------------

CATALOG = "users"
SCHEMA = "subhannita_sarcar"

SETUP_STATEMENTS = [
    f"CREATE CATALOG IF NOT EXISTS {CATALOG}",
    f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}",

    # ---- Certification requests queue ----
    f"""
    CREATE TABLE IF NOT EXISTS {CATALOG}.{SCHEMA}.certification_requests (
        request_id      STRING      NOT NULL COMMENT 'UUID for the request',
        table_fqn       STRING      NOT NULL COMMENT 'Fully-qualified table name (catalog.schema.table)',
        submitted_by    STRING      NOT NULL COMMENT 'Email of the data producer who submitted',
        submitted_at    STRING      NOT NULL COMMENT 'ISO-8601 timestamp of submission',
        status          STRING      NOT NULL COMMENT 'pending | approved | rejected',
        reviewer        STRING               COMMENT 'Email of the IM reviewer',
        reviewed_at     STRING               COMMENT 'ISO-8601 timestamp of review',
        reviewer_notes  STRING               COMMENT 'Free-text notes from the reviewer'
    )
    USING DELTA
    COMMENT 'Queue of table certification requests for the IM team'
    """,

    # ---- Simulated notifications ----
    f"""
    CREATE TABLE IF NOT EXISTS {CATALOG}.{SCHEMA}.certification_notifications (
        request_id            STRING NOT NULL COMMENT 'References certification_requests.request_id',
        table_fqn             STRING NOT NULL COMMENT 'Fully-qualified table name',
        submitted_by          STRING NOT NULL COMMENT 'Email of the submitter',
        notification_message  STRING NOT NULL COMMENT 'Human-readable notification body',
        created_at            STRING NOT NULL COMMENT 'ISO-8601 timestamp'
    )
    USING DELTA
    COMMENT 'Simulated notification log for certification events'
    """,
]


def run_in_notebook(spark) -> None:
    """Execute inside a Databricks notebook where `spark` is available."""
    for stmt in SETUP_STATEMENTS:
        print(f">>> Executing:\n{stmt.strip()[:120]}...")
        spark.sql(stmt)
    print("\nSetup complete.")


def run_standalone() -> None:
    """Execute from a local machine or CI using the Databricks SDK."""
    import os
    from databricks.sdk import WorkspaceClient

    w = WorkspaceClient()

    wh_id = os.environ.get("DATABRICKS_WAREHOUSE_ID")
    if not wh_id:
        warehouses = list(w.warehouses.list())
        running = [wh for wh in warehouses if str(wh.state) == "RUNNING"]
        if not running:
            raise RuntimeError(
                "No running SQL warehouse found. Start one before running setup."
            )
        wh_id = running[0].id

    for stmt in SETUP_STATEMENTS:
        print(f">>> Executing:\n{stmt.strip()[:120]}...")
        w.statement_execution.execute_statement(
            warehouse_id=wh_id,
            statement=stmt,
            wait_timeout="30s",
        )
    print("\nSetup complete.")


if __name__ == "__main__":
    try:
        # If running inside a Databricks notebook, `spark` is in the global scope
        run_in_notebook(spark)  # type: ignore[name-defined]
    except NameError:
        run_standalone()
