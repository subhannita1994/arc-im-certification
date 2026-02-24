# ---------------------------------------------------------------------------
# uc_helpers.py — Unity Catalog SDK interactions for the Certification POC
# ---------------------------------------------------------------------------
from __future__ import annotations

import os
import uuid
from datetime import datetime, timezone
from typing import Any

from databricks.sdk import WorkspaceClient

import config

# ---------------------------------------------------------------------------
# Client initialisation
# ---------------------------------------------------------------------------

def get_workspace_client() -> WorkspaceClient:
    """Return a WorkspaceClient using the ambient credentials.

    Inside a Databricks App this picks up the service-principal token
    automatically.  When running in a notebook it uses the notebook
    session credentials.
    """
    return WorkspaceClient()


# ---------------------------------------------------------------------------
# SQL execution
# ---------------------------------------------------------------------------

def _get_warehouse_id(w: WorkspaceClient) -> str:
    """Return the SQL warehouse ID from the app resource config, or
    fall back to discovering the first running warehouse."""
    wh_id = os.environ.get("DATABRICKS_WAREHOUSE_ID")
    if wh_id:
        return wh_id

    warehouses = list(w.warehouses.list())
    running = [wh for wh in warehouses if str(wh.state) == "RUNNING"]
    if not running:
        raise RuntimeError(
            "No running SQL warehouse found. Start a warehouse or configure "
            "the sql-warehouse app resource."
        )
    return running[0].id


def _run_sql(w: WorkspaceClient, sql: str) -> Any:
    """Execute a SQL statement via the Statement Execution API."""
    wh_id = _get_warehouse_id(w)

    from databricks.sdk.service.sql import StatementState

    resp = w.statement_execution.execute_statement(
        warehouse_id=wh_id,
        statement=sql,
        wait_timeout="30s",
    )
    if resp.status and resp.status.state == StatementState.FAILED:
        raise RuntimeError(f"SQL execution failed: {resp.status.error}")
    return resp


# ---------------------------------------------------------------------------
# Tag helpers  (uses ALTER TABLE … SET TAGS / UNSET TAGS SQL)
# ---------------------------------------------------------------------------

def set_table_tags(
    w: WorkspaceClient,
    table_fqn: str,
    tags: dict[str, str],
) -> None:
    """Apply one or more key-value tags to a UC table via SQL."""
    if not tags:
        return
    pairs = ", ".join(
        f"'{k}' = '{v.replace(chr(39), chr(39)+chr(39))}'" for k, v in tags.items()
    )
    _run_sql(w, f"ALTER TABLE {table_fqn} SET TAGS ({pairs})")


def delete_table_tags(
    w: WorkspaceClient,
    table_fqn: str,
    keys: list[str],
) -> None:
    """Remove specific tag keys from a UC table via SQL."""
    if not keys:
        return
    key_list = ", ".join(f"'{k}'" for k in keys)
    _run_sql(w, f"ALTER TABLE {table_fqn} UNSET TAGS ({key_list})")


def get_table_tags(
    w: WorkspaceClient,
    table_fqn: str,
) -> dict[str, str]:
    """Read current tags from a UC table using information_schema."""
    catalog, schema, table = table_fqn.split(".")
    sql = f"""
    SELECT tag_name, tag_value
    FROM {catalog}.information_schema.table_tags
    WHERE schema_name = '{schema}'
      AND table_name  = '{table}'
    """
    resp = _run_sql(w, sql)
    if resp.result is None or resp.result.data_array is None:
        return {}
    return {row[0]: (row[1] or "") for row in resp.result.data_array}


# ---------------------------------------------------------------------------
# Table description helpers
# ---------------------------------------------------------------------------

def get_table_description(w: WorkspaceClient, table_fqn: str) -> str:
    """Return the existing UC table description (or empty string)."""
    table_info = w.tables.get(table_fqn)
    return table_info.comment or ""


def set_table_description(
    w: WorkspaceClient,
    table_fqn: str,
    description: str,
) -> None:
    """Update the comment/description on a UC table via SQL."""
    safe_desc = description.replace("'", "''")
    _run_sql(w, f"COMMENT ON TABLE {table_fqn} IS '{safe_desc}'")


# ---------------------------------------------------------------------------
# Certification-status tag shortcuts
# ---------------------------------------------------------------------------

def mark_pending(w: WorkspaceClient, table_fqn: str) -> None:
    set_table_tags(w, table_fqn, {config.TAG_CERTIFICATION_STATUS: config.STATUS_PENDING})


def mark_certified(w: WorkspaceClient, table_fqn: str) -> None:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    set_table_tags(w, table_fqn, {
        config.TAG_CERTIFICATION_STATUS: config.STATUS_CERTIFIED,
        config.TAG_CERTIFIED_ON: now_iso,
    })


def mark_rejected(w: WorkspaceClient, table_fqn: str) -> None:
    set_table_tags(w, table_fqn, {config.TAG_CERTIFICATION_STATUS: config.STATUS_REJECTED})


# ---------------------------------------------------------------------------
# Metadata tags from the intake form
# ---------------------------------------------------------------------------

def apply_intake_tags(
    w: WorkspaceClient,
    table_fqn: str,
    form_data: dict[str, str],
) -> None:
    """Write all intake-form metadata as UC tags in a single call."""
    tag_mapping: dict[str, str] = {}
    field_to_tag = {
        "data_source": config.TAG_DATA_SOURCE,
        "refresh_cadence": config.TAG_REFRESH_CADENCE,
        "data_owner_name": config.TAG_DATA_OWNER_NAME,
        "data_owner_email": config.TAG_DATA_OWNER_EMAIL,
        "pii_classification": config.TAG_PII_CLASSIFICATION,
        "intended_consumers": config.TAG_INTENDED_CONSUMERS,
        "business_criticality": config.TAG_BUSINESS_CRITICALITY,
        "retention_policy": config.TAG_RETENTION_POLICY,
        "quality_notes": config.TAG_QUALITY_NOTES,
    }
    for field, tag_key in field_to_tag.items():
        val = form_data.get(field, "").strip()
        if val:
            tag_mapping[tag_key] = val

    if tag_mapping:
        set_table_tags(w, table_fqn, tag_mapping)


# ---------------------------------------------------------------------------
# Delta queue helpers
# ---------------------------------------------------------------------------

def insert_certification_request(
    w: WorkspaceClient,
    table_fqn: str,
    submitted_by: str,
) -> str:
    """Insert a new row into the certification_requests Delta table.

    Returns the generated request_id (UUID).
    """
    request_id = str(uuid.uuid4())
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    sql = f"""
    INSERT INTO {config.REQUESTS_TABLE}
    (request_id, table_fqn, submitted_by, submitted_at, status, reviewer, reviewed_at, reviewer_notes)
    VALUES
    ('{request_id}', '{table_fqn}', '{submitted_by}', '{now_iso}', 'pending', NULL, NULL, NULL)
    """
    _run_sql(w, sql)
    return request_id


def insert_notification(
    w: WorkspaceClient,
    request_id: str,
    table_fqn: str,
    submitted_by: str,
    message: str,
) -> None:
    """Insert a simulated notification into the notifications Delta table."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    safe_message = message.replace("'", "''")

    sql = f"""
    INSERT INTO {config.NOTIFICATIONS_TABLE}
    (request_id, table_fqn, submitted_by, notification_message, created_at)
    VALUES
    ('{request_id}', '{table_fqn}', '{submitted_by}', '{safe_message}', '{now_iso}')
    """
    _run_sql(w, sql)


def get_pending_requests(w: WorkspaceClient) -> list[dict[str, Any]]:
    """Return all pending certification requests as a list of dicts."""
    sql = f"""
    SELECT request_id, table_fqn, submitted_by, submitted_at, status,
           reviewer, reviewed_at, reviewer_notes
    FROM {config.REQUESTS_TABLE}
    WHERE status = 'pending'
    ORDER BY submitted_at DESC
    """
    resp = _run_sql(w, sql)
    if resp.result is None or resp.result.data_array is None:
        return []

    columns = [c.name for c in resp.manifest.schema.columns]
    return [dict(zip(columns, row)) for row in resp.result.data_array]


def get_all_requests(w: WorkspaceClient) -> list[dict[str, Any]]:
    """Return all certification requests (any status) as a list of dicts."""
    sql = f"""
    SELECT request_id, table_fqn, submitted_by, submitted_at, status,
           reviewer, reviewed_at, reviewer_notes
    FROM {config.REQUESTS_TABLE}
    ORDER BY submitted_at DESC
    """
    resp = _run_sql(w, sql)
    if resp.result is None or resp.result.data_array is None:
        return []

    columns = [c.name for c in resp.manifest.schema.columns]
    return [dict(zip(columns, row)) for row in resp.result.data_array]


def update_request_status(
    w: WorkspaceClient,
    request_id: str,
    new_status: str,
    reviewer: str,
    reviewer_notes: str = "",
) -> None:
    """Update the status, reviewer, and reviewed_at on a request row."""
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
    safe_notes = reviewer_notes.replace("'", "''")

    sql = f"""
    UPDATE {config.REQUESTS_TABLE}
    SET status = '{new_status}',
        reviewer = '{reviewer}',
        reviewed_at = '{now_iso}',
        reviewer_notes = '{safe_notes}'
    WHERE request_id = '{request_id}'
    """
    _run_sql(w, sql)
