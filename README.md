# ARC IM Certification — POC

A lightweight, manually-triggered Databricks App that lets a data producer submit a table for certification, routes it through an IM (Information Management) approval queue, and keeps Unity Catalog tags in sync at every stage.

## Repository layout

| File | Purpose |
|---|---|
| `config.py` | Approver email list, catalog/schema names, UC tag key constants |
| `uc_helpers.py` | All Unity Catalog SDK interactions — tag reads/writes, table descriptions, Delta queue CRUD |
| `setup.py` | One-time bootstrap: creates the governance catalog, schema, and two Delta queue tables |
| `app.py` | The Databricks App (Dash). Two tabs: **Submit for Certification** and **Approvals Queue** |
| `requirements.txt` | Python dependencies |

## Prerequisites

- An Azure Databricks workspace with Unity Catalog enabled
- A SQL warehouse in the **RUNNING** state (the SDK uses it for statement execution)
- The Databricks Apps feature enabled on the workspace
- A service principal (or user account) with:
  - `USE CATALOG` / `USE SCHEMA` on `users.subhannita_sarcar`
  - `CREATE TABLE` in `users.subhannita_sarcar` (for setup)
  - `SELECT`, `INSERT`, `UPDATE` on the two queue tables
  - `ALTER` / `SET TAGS` on any table that will be submitted for certification

## 1 — Run the setup script

The setup script creates the catalog, schema, and Delta tables if they do not already exist.

### Option A: Databricks notebook

Upload `setup.py` as a notebook (or paste its contents into a Python cell) and run it. The script auto-detects the `spark` session.

### Option B: Databricks CLI / local

```bash
pip install databricks-sdk
# Ensure DATABRICKS_HOST and DATABRICKS_TOKEN are set
python setup.py
```

## 2 — Deploy the App

### Using the Databricks Apps UI

1. Go to **Compute → Apps → Create App**.
2. Set the app name (e.g. `arc-im-certification`).
3. Upload all project files (`app.py`, `config.py`, `uc_helpers.py`, `requirements.txt`).
4. The framework will install dependencies from `requirements.txt` automatically.
5. Set the entrypoint to `app.py` (Databricks Apps detects the Flask `server` object).
6. Grant the app's service principal the permissions listed in Prerequisites.

### Using the Databricks CLI

```bash
# From the project root
databricks apps create arc-im-certification \
  --description "ARC IM Certification POC"

databricks apps deploy arc-im-certification ./
```

## 3 — Configure approvers

Edit the `APPROVER_EMAILS` list in `config.py` to include the email addresses of everyone who should have access to the Approvals Queue tab.

```python
APPROVER_EMAILS = [
    "subhannita.sarcar@databricks.com",
    "another.approver@example.com",
]
```

## 4 — Use the App

### Submit for Certification (Tab 1)

1. Enter a 3-part table name (e.g. `my_catalog.my_schema.sales_daily`).
2. Click **Look up table** — the app validates the table exists in UC and immediately tags it `certification_status = pending_certification`.
3. Fill in the intake metadata form.
4. Click **Submit Certification Request** — metadata tags are written to UC, a row is inserted into the `certification_requests` queue, and a simulated notification is written to `certification_notifications`.

### Approvals Queue (Tab 2)

1. Only users whose email is in `APPROVER_EMAILS` can see the queue.
2. Each pending request shows the submitted metadata inline (read from UC tags).
3. Click **Approve** to certify the table (sets `certification_status = certified` and adds a `certified_on` date tag).
4. Click **Reject** (with mandatory reviewer notes) to reject it (`certification_status = rejected`).

## Unity Catalog tags applied

| Tag key | Set when | Values |
|---|---|---|
| `certification_status` | Lookup / Approve / Reject | `pending_certification`, `certified`, `rejected` |
| `data_source` | Submission | Free text |
| `refresh_cadence` | Submission | `real_time`, `hourly`, `daily`, `weekly`, `monthly`, `ad_hoc` |
| `data_owner_name` | Submission | Free text |
| `data_owner_email` | Submission | Free text |
| `pii_classification` | Submission | `none`, `low`, `medium`, `high` |
| `intended_consumers` | Submission | Free text |
| `business_criticality` | Submission | `low`, `medium`, `high`, `critical` |
| `retention_policy` | Submission | Free text |
| `quality_notes` | Submission | Free text |
| `certified_on` | Approval | ISO-8601 date |

## Future enhancements

- Replace hardcoded approver list with a Unity Catalog group lookup
- Add column-level tagging (e.g. PII per column)
- Real email / Slack notifications via Databricks Workflows
- Audit log dashboard built on the Delta queue tables
- OBO (on-behalf-of) token pattern for reviewer attribution
