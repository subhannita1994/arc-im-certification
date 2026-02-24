# ---------------------------------------------------------------------------
# app.py — ARC IM Certification POC  (Databricks App, Dash-based)
# ---------------------------------------------------------------------------
from __future__ import annotations

import os
import traceback
from datetime import datetime, timezone

import dash
from dash import dcc, html, dash_table, callback_context, no_update
from dash.dependencies import Input, Output, State
import dash_bootstrap_components as dbc

import config
import uc_helpers

# ---------------------------------------------------------------------------
# Dash application
# ---------------------------------------------------------------------------
app = dash.Dash(
    __name__,
    external_stylesheets=[dbc.themes.FLATLY],
    suppress_callback_exceptions=True,
    title="ARC IM Certification",
)

# Databricks Apps looks for `app.server` (the Flask instance) or exposes on 8050
server = app.server

# ---------------------------------------------------------------------------
# Shared UI helpers
# ---------------------------------------------------------------------------
TOAST_STYLE = {
    "position": "fixed", "top": 20, "right": 20, "width": 420, "zIndex": 9999,
}


def _current_user_email() -> str:
    """Best-effort: return the current user email.

    Inside a Databricks App the DATABRICKS_USER env var is usually
    populated.  Falls back to querying the SDK.
    """
    email = os.environ.get("DATABRICKS_USER") or os.environ.get("USER_EMAIL")
    if email:
        return email
    try:
        w = uc_helpers.get_workspace_client()
        me = w.current_user.me()
        return me.user_name or "unknown"
    except Exception:
        return "unknown"


# ---------------------------------------------------------------------------
# Layout
# ---------------------------------------------------------------------------
app.layout = dbc.Container(
    fluid=True,
    className="py-4",
    children=[
        dbc.Row(dbc.Col(html.H2("ARC IM Certification Portal", className="mb-0"))),
        dbc.Row(dbc.Col(html.P(
            "Lightweight POC for table certification in Unity Catalog",
            className="text-muted mb-3",
        ))),
        dbc.Tabs(id="main-tabs", active_tab="tab-submit", children=[
            dbc.Tab(label="Submit for Certification", tab_id="tab-submit"),
            dbc.Tab(label="Approvals Queue", tab_id="tab-approvals"),
        ]),
        html.Div(id="tab-content", className="mt-3"),
    ],
)


# ---- Tab 1: Submit for Certification ----
def _submit_tab():
    return dbc.Card(dbc.CardBody([
        html.H4("New Certification Request", className="mb-3"),

        # Step 1 — Table lookup
        dbc.Row([
            dbc.Col([
                dbc.Label("Table (catalog.schema.table)"),
                dbc.Input(
                    id="input-table-fqn", type="text",
                    placeholder="e.g. my_catalog.my_schema.my_table",
                ),
            ], md=8),
            dbc.Col([
                dbc.Label("\u00a0"),  # spacer
                dbc.Button(
                    "Look up table", id="btn-lookup", color="secondary",
                    className="w-100",
                ),
            ], md=4),
        ], className="mb-3"),

        html.Div(id="lookup-feedback"),

        # Step 2 — Intake form (hidden until lookup succeeds)
        html.Div(id="intake-form-wrapper", style={"display": "none"}, children=[
            html.Hr(),
            html.H5("Intake Metadata", className="mb-3"),

            dbc.Row([
                dbc.Col([
                    dbc.Label("Table Description"),
                    dbc.Textarea(id="input-description", rows=3),
                ], md=12),
            ], className="mb-3"),

            dbc.Row([
                dbc.Col([
                    dbc.Label("Data Source / Origin System"),
                    dbc.Input(id="input-data-source", type="text"),
                ], md=6),
                dbc.Col([
                    dbc.Label("Refresh Cadence"),
                    dbc.Select(
                        id="input-refresh-cadence",
                        options=[{"label": o, "value": o}
                                 for o in config.REFRESH_CADENCE_OPTIONS],
                    ),
                ], md=6),
            ], className="mb-3"),

            dbc.Row([
                dbc.Col([
                    dbc.Label("Data Owner Name"),
                    dbc.Input(id="input-owner-name", type="text"),
                ], md=6),
                dbc.Col([
                    dbc.Label("Data Owner Email"),
                    dbc.Input(id="input-owner-email", type="email"),
                ], md=6),
            ], className="mb-3"),

            dbc.Row([
                dbc.Col([
                    dbc.Label("PII Classification"),
                    dbc.Select(
                        id="input-pii",
                        options=[{"label": o, "value": o}
                                 for o in config.PII_CLASSIFICATION_OPTIONS],
                    ),
                ], md=4),
                dbc.Col([
                    dbc.Label("Business Criticality"),
                    dbc.Select(
                        id="input-criticality",
                        options=[{"label": o, "value": o}
                                 for o in config.BUSINESS_CRITICALITY_OPTIONS],
                    ),
                ], md=4),
                dbc.Col([
                    dbc.Label("Intended Consumers / Use Cases"),
                    dbc.Input(id="input-consumers", type="text"),
                ], md=4),
            ], className="mb-3"),

            dbc.Row([
                dbc.Col([
                    dbc.Label("Data Retention Policy"),
                    dbc.Input(id="input-retention", type="text"),
                ], md=6),
                dbc.Col([
                    dbc.Label("Known Data Quality Issues / Caveats"),
                    dbc.Textarea(id="input-quality-notes", rows=2),
                ], md=6),
            ], className="mb-3"),

            dbc.Button(
                "Submit Certification Request",
                id="btn-submit", color="primary", size="lg", className="mt-2",
            ),
            html.Div(id="submit-feedback", className="mt-3"),
        ]),
    ]))


# ---- Tab 2: Approvals Queue ----
def _approvals_tab():
    return dbc.Card(dbc.CardBody([
        html.H4("Pending Certification Requests", className="mb-3"),
        dbc.Button("Refresh", id="btn-refresh-queue", color="info",
                   size="sm", className="mb-3"),
        html.Div(id="approvals-gate"),
    ]))


# ---------------------------------------------------------------------------
# Callbacks
# ---------------------------------------------------------------------------

# ---- Route tabs ----
@app.callback(
    Output("tab-content", "children"),
    Input("main-tabs", "active_tab"),
)
def render_tab(active):
    if active == "tab-submit":
        return _submit_tab()
    return _approvals_tab()


# ---- Table lookup ----
@app.callback(
    Output("lookup-feedback", "children"),
    Output("intake-form-wrapper", "style"),
    Output("input-description", "value"),
    Input("btn-lookup", "n_clicks"),
    State("input-table-fqn", "value"),
    prevent_initial_call=True,
)
def lookup_table(n_clicks, table_fqn):
    if not table_fqn or len(table_fqn.split(".")) != 3:
        return (
            dbc.Alert("Please enter a valid 3-part table name.", color="warning"),
            {"display": "none"},
            "",
        )
    try:
        w = uc_helpers.get_workspace_client()
        # Tag the table as pending immediately
        uc_helpers.mark_pending(w, table_fqn)
        desc = uc_helpers.get_table_description(w, table_fqn)
        return (
            dbc.Alert(
                f"Table '{table_fqn}' found and tagged as pending_certification.",
                color="success",
            ),
            {"display": "block"},
            desc,
        )
    except Exception as exc:
        return (
            dbc.Alert(f"Error: {exc}", color="danger"),
            {"display": "none"},
            "",
        )


# ---- Submit certification request ----
@app.callback(
    Output("submit-feedback", "children"),
    Input("btn-submit", "n_clicks"),
    State("input-table-fqn", "value"),
    State("input-description", "value"),
    State("input-data-source", "value"),
    State("input-refresh-cadence", "value"),
    State("input-owner-name", "value"),
    State("input-owner-email", "value"),
    State("input-pii", "value"),
    State("input-criticality", "value"),
    State("input-consumers", "value"),
    State("input-retention", "value"),
    State("input-quality-notes", "value"),
    prevent_initial_call=True,
)
def submit_request(
    n_clicks,
    table_fqn, description,
    data_source, refresh_cadence,
    owner_name, owner_email,
    pii, criticality, consumers,
    retention, quality_notes,
):
    if not table_fqn:
        return dbc.Alert("Table name missing.", color="warning")
    try:
        w = uc_helpers.get_workspace_client()
        submitter = _current_user_email()

        # 1. Write table description
        if description:
            uc_helpers.set_table_description(w, table_fqn, description)

        # 2. Apply metadata tags
        form_data = {
            "data_source": data_source or "",
            "refresh_cadence": refresh_cadence or "",
            "data_owner_name": owner_name or "",
            "data_owner_email": owner_email or "",
            "pii_classification": pii or "",
            "business_criticality": criticality or "",
            "intended_consumers": consumers or "",
            "retention_policy": retention or "",
            "quality_notes": quality_notes or "",
        }
        uc_helpers.apply_intake_tags(w, table_fqn, form_data)

        # 3. Insert queue record
        request_id = uc_helpers.insert_certification_request(
            w, table_fqn, submitter,
        )

        # 4. Insert simulated notification
        msg = (
            f"New certification request ({request_id}) for table "
            f"'{table_fqn}' submitted by {submitter}. Please review."
        )
        uc_helpers.insert_notification(w, request_id, table_fqn, submitter, msg)

        return dbc.Alert(
            [
                html.Strong("Success! "),
                f"Request {request_id} created. The IM team has been notified.",
            ],
            color="success",
        )
    except Exception as exc:
        return dbc.Alert(f"Submission failed: {exc}", color="danger")


# ---- Approvals: load pending queue ----
@app.callback(
    Output("approvals-gate", "children"),
    Input("btn-refresh-queue", "n_clicks"),
    prevent_initial_call=False,
)
def load_approvals(n_clicks):
    user_email = _current_user_email()
    if user_email.lower() not in [e.lower() for e in config.APPROVER_EMAILS]:
        return dbc.Alert(
            f"Access denied. '{user_email}' is not in the approver list.",
            color="danger",
        )
    try:
        w = uc_helpers.get_workspace_client()
        rows = uc_helpers.get_pending_requests(w)
        if not rows:
            return dbc.Alert("No pending requests.", color="info")

        cards: list = []
        for row in rows:
            rid = row["request_id"]

            # Try to fetch submitted metadata tags for this table
            tag_summary = ""
            try:
                tags = uc_helpers.get_table_tags(w, row["table_fqn"])
                display_keys = [
                    config.TAG_DATA_SOURCE, config.TAG_REFRESH_CADENCE,
                    config.TAG_DATA_OWNER_NAME, config.TAG_DATA_OWNER_EMAIL,
                    config.TAG_PII_CLASSIFICATION, config.TAG_INTENDED_CONSUMERS,
                    config.TAG_BUSINESS_CRITICALITY, config.TAG_RETENTION_POLICY,
                    config.TAG_QUALITY_NOTES,
                ]
                tag_lines = [f"{k}: {tags[k]}" for k in display_keys if k in tags]
                tag_summary = "\n".join(tag_lines)
            except Exception:
                tag_summary = "(could not load tags)"

            cards.append(
                dbc.Card([
                    dbc.CardHeader(html.Strong(row["table_fqn"])),
                    dbc.CardBody([
                        html.P([
                            html.Strong("Request ID: "), row["request_id"], html.Br(),
                            html.Strong("Submitted by: "), row["submitted_by"], html.Br(),
                            html.Strong("Submitted at: "), row["submitted_at"],
                        ]),
                        html.H6("Submitted Metadata"),
                        html.Pre(tag_summary, className="bg-light p-2 rounded"),
                        dbc.Row([
                            dbc.Col(
                                dbc.Button(
                                    "Approve", id={"type": "btn-approve", "index": rid},
                                    color="success", size="sm",
                                ),
                                width="auto",
                            ),
                            dbc.Col(
                                dbc.Button(
                                    "Reject", id={"type": "btn-reject", "index": rid},
                                    color="danger", size="sm",
                                ),
                                width="auto",
                            ),
                            dbc.Col(
                                dbc.Input(
                                    id={"type": "input-reviewer-notes", "index": rid},
                                    placeholder="Reviewer notes (required for rejection)",
                                    type="text",
                                ),
                            ),
                        ], className="mt-2"),
                        html.Div(id={"type": "review-feedback", "index": rid},
                                 className="mt-2"),
                    ]),
                ], className="mb-3"),
            )
        return html.Div(cards)
    except Exception as exc:
        return dbc.Alert(f"Error loading queue: {exc}", color="danger")


# ---- Approve / Reject actions ----
@app.callback(
    Output({"type": "review-feedback", "index": dash.MATCH}, "children"),
    Input({"type": "btn-approve", "index": dash.MATCH}, "n_clicks"),
    Input({"type": "btn-reject", "index": dash.MATCH}, "n_clicks"),
    State({"type": "input-reviewer-notes", "index": dash.MATCH}, "value"),
    prevent_initial_call=True,
)
def handle_review(approve_clicks, reject_clicks, notes):
    ctx = callback_context
    if not ctx.triggered:
        return no_update

    trigger = ctx.triggered[0]
    prop_id = trigger["prop_id"]
    request_id = dash.callback_context.triggered_id["index"]

    reviewer = _current_user_email()
    w = uc_helpers.get_workspace_client()

    # Determine which button was pressed
    is_approve = "btn-approve" in prop_id

    try:
        # Fetch the table_fqn from the request
        all_reqs = uc_helpers.get_pending_requests(w)
        target = next((r for r in all_reqs if r["request_id"] == request_id), None)
        if target is None:
            return dbc.Alert("Request not found or already processed.", color="warning")

        table_fqn = target["table_fqn"]

        if is_approve:
            uc_helpers.update_request_status(w, request_id, "approved", reviewer, notes or "")
            uc_helpers.mark_certified(w, table_fqn)

            uc_helpers.insert_notification(
                w, request_id, table_fqn, reviewer,
                f"Table '{table_fqn}' has been APPROVED by {reviewer}.",
            )
            return dbc.Alert("Approved and certified.", color="success")
        else:
            if not notes or not notes.strip():
                return dbc.Alert(
                    "Reviewer notes are mandatory for rejection.", color="warning",
                )
            uc_helpers.update_request_status(w, request_id, "rejected", reviewer, notes)
            uc_helpers.mark_rejected(w, table_fqn)

            uc_helpers.insert_notification(
                w, request_id, table_fqn, reviewer,
                f"Table '{table_fqn}' has been REJECTED by {reviewer}. Notes: {notes}",
            )
            return dbc.Alert("Rejected.", color="danger")
    except Exception as exc:
        return dbc.Alert(f"Review action failed: {exc}", color="danger")


# ---------------------------------------------------------------------------
# Entrypoint
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    port = int(os.environ.get("DATABRICKS_APP_PORT", 8050))
    app.run(host="0.0.0.0", port=port, debug=False)
