"""Quickview — a lightweight, no-code exploratory data analysis tool.
Upload a CSV/XLSX/JSON file, look around, filter it, run SQL against it,
chart it, and export it. Nothing is saved to disk; the DataFrame for each
browser session lives only in memory for the lifetime of the process.
"""
import io
import secrets

import numpy as np
import pandas as pd
from flask import Flask, jsonify, render_template, request, send_file, session

from services import analyzer, charts, loader, sql_engine

app = Flask(__name__)
app.secret_key = secrets.token_hex(16)

# session id -> {"original": DataFrame, "current": DataFrame,
#                "chart_png": bytes, "chart_pdf": bytes}
DATASTORE = {}


def get_session_id():
    if "sid" not in session:
        session["sid"] = secrets.token_hex(16)
    return session["sid"]


def get_current_df():
    """Return the current working DataFrame for this browser session, or None."""
    entry = DATASTORE.get(get_session_id())
    return entry["current"] if entry else None


def set_current_df(df):
    DATASTORE[get_session_id()]["current"] = df


def error(message, status=400):
    return jsonify({"error": message}), status


# ── Pages ──────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


# ── Upload ─────────────────────────────────────────────────────────────

@app.route("/upload", methods=["POST"])
def upload():
    uploaded_file = request.files.get("file")
    if not uploaded_file or uploaded_file.filename == "":
        return error("No file selected.")

    if not loader.is_allowed_file(uploaded_file.filename):
        return error("Unsupported file type. Please upload a CSV, XLSX, or JSON file.")

    try:
        df = loader.load_dataframe(uploaded_file)
    except ValueError as exc:
        return error(str(exc))

    DATASTORE[get_session_id()] = {
        "original": df,
        "current": df.copy(),
        "chart_png": None,
        "chart_pdf": None,
    }

    return jsonify({
        "filename": uploaded_file.filename,
        "overview": analyzer.get_overview(df),
        "describe": analyzer.get_describe(df),
        "preview": analyzer.get_preview(df, mode="head", n=10),
    })


# ── Viewing (non-destructive: head/tail/sample, search, sort, column pick) ─

@app.route("/view", methods=["POST"])
def view():
    df = get_current_df()
    if df is None:
        return error("Upload a file first.", 404)

    params = request.get_json(force=True) or {}
    mode = params.get("mode", "head")
    rows = int(params.get("rows", 10))
    columns = params.get("columns") or None
    search = (params.get("search") or "").strip()
    sort_col = params.get("sort_col") or None
    sort_dir = params.get("sort_dir", "asc")

    view_df = df

    if search:
        mask = view_df.astype(str).apply(
            lambda col: col.str.contains(search, case=False, na=False)
        ).any(axis=1)
        view_df = view_df[mask]

    if sort_col and sort_col in view_df.columns:
        view_df = view_df.sort_values(by=sort_col, ascending=(sort_dir == "asc"))

    if columns:
        valid_columns = [c for c in columns if c in view_df.columns]
        if valid_columns:
            view_df = view_df[valid_columns]

    matched_rows = len(view_df)
    preview = analyzer.get_preview(view_df, mode=mode, n=rows)

    return jsonify({"preview": preview, "matched_rows": matched_rows})


# ── Transforms (destructive: mutate the stored current DataFrame) ──────

@app.route("/transform", methods=["POST"])
def transform():
    entry = DATASTORE.get(get_session_id())
    if entry is None:
        return error("Upload a file first.", 404)

    params = request.get_json(force=True) or {}
    action = params.get("action")
    df = entry["current"]

    try:
        if action == "drop_columns":
            columns = params.get("columns", [])
            df = df.drop(columns=[c for c in columns if c in df.columns])

        elif action == "dropna":
            df = df.dropna()

        elif action == "fillna":
            method = params.get("method")
            numeric_cols = df.select_dtypes(include="number").columns
            if method == "mean":
                df[numeric_cols] = df[numeric_cols].fillna(df[numeric_cols].mean())
            elif method == "median":
                df[numeric_cols] = df[numeric_cols].fillna(df[numeric_cols].median())
            elif method == "mode":
                for col in df.columns:
                    mode_values = df[col].mode()
                    if not mode_values.empty:
                        df[col] = df[col].fillna(mode_values.iloc[0])
            else:
                return error("Unknown fill method.")

        elif action == "drop_duplicates":
            df = df.drop_duplicates()

        elif action == "filter":
            df = apply_filter(df, params.get("column"), params.get("operator"), params.get("value"))

        elif action == "reset":
            df = entry["original"].copy()

        else:
            return error("Unknown transform action.")

    except Exception as exc:
        return error(f"Couldn't apply that action: {exc}")

    entry["current"] = df

    return jsonify({
        "overview": analyzer.get_overview(df),
        "preview": analyzer.get_preview(df, mode="head", n=10),
        "describe": analyzer.get_describe(df),
    })


def apply_filter(df, column, operator, value):
    if column not in df.columns:
        raise ValueError(f"Column '{column}' not found.")

    series = df[column]
    if operator in ("gt", "gte", "lt", "lte"):
        numeric_value = float(value)
        numeric_series = pd.to_numeric(series, errors="coerce")
        comparisons = {
            "gt": numeric_series > numeric_value,
            "gte": numeric_series >= numeric_value,
            "lt": numeric_series < numeric_value,
            "lte": numeric_series <= numeric_value,
        }
        mask = comparisons[operator]
    elif operator == "equals":
        mask = series.astype(str) == str(value)
    elif operator == "not_equals":
        mask = series.astype(str) != str(value)
    elif operator == "contains":
        mask = series.astype(str).str.contains(str(value), case=False, na=False)
    else:
        raise ValueError(f"Unknown filter operator: {operator}")

    return df[mask]


# ── SQL workspace ────────────────────────────────────────────────────────

@app.route("/sql", methods=["POST"])
def run_sql():
    df = get_current_df()
    if df is None:
        return error("Upload a file first.", 404)

    query = (request.get_json(force=True) or {}).get("query", "")
    result_df, err = sql_engine.run_query(df, query)

    if err:
        return error(err)

    return jsonify({
        "preview": analyzer.get_preview(result_df, mode="head", n=200),
        "row_count": len(result_df),
        "columns": list(result_df.columns.astype(str)),
    })


# ── Export ───────────────────────────────────────────────────────────────

@app.route("/export/<file_format>")
def export(file_format):
    df = get_current_df()
    if df is None:
        return error("Upload a file first.", 404)

    buffer = io.BytesIO()
    if file_format == "csv":
        df.to_csv(buffer, index=False)
        mimetype, filename = "text/csv", "quickview_export.csv"
    elif file_format == "xlsx":
        df.to_excel(buffer, index=False, engine="openpyxl")
        mimetype, filename = (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "quickview_export.xlsx",
        )
    elif file_format == "json":
        buffer.write(df.to_json(orient="records", indent=2).encode("utf-8"))
        mimetype, filename = "application/json", "quickview_export.json"
    else:
        return error("Unsupported export format.")

    buffer.seek(0)
    return send_file(buffer, mimetype=mimetype, as_attachment=True, download_name=filename)


# ── Charts ───────────────────────────────────────────────────────────────

@app.route("/chart", methods=["POST"])
def make_chart():
    entry = DATASTORE.get(get_session_id())
    if entry is None:
        return error("Upload a file first.", 404)

    params = request.get_json(force=True) or {}
    df = entry["current"]

    try:
        fig = charts.generate_chart(
            df,
            chart_type=params.get("chart_type"),
            x=params.get("x") or None,
            y=params.get("y") or None,
            hue=params.get("hue") or None,
        )
        png_bytes = charts.figure_to_bytes(fig, "png")

        fig_for_pdf = charts.generate_chart(
            df,
            chart_type=params.get("chart_type"),
            x=params.get("x") or None,
            y=params.get("y") or None,
            hue=params.get("hue") or None,
        )
        pdf_bytes = charts.figure_to_bytes(fig_for_pdf, "pdf")
    except ValueError as exc:
        return error(str(exc))

    entry["chart_png"] = png_bytes
    entry["chart_pdf"] = pdf_bytes

    import base64
    return jsonify({"image": base64.b64encode(png_bytes).decode("ascii")})


@app.route("/chart/download/<file_format>")
def download_chart(file_format):
    entry = DATASTORE.get(get_session_id())
    if entry is None or not entry.get("chart_png"):
        return error("Generate a chart first.", 404)

    if file_format == "png":
        data, mimetype, filename = entry["chart_png"], "image/png", "quickview_chart.png"
    elif file_format == "pdf":
        data, mimetype, filename = entry["chart_pdf"], "application/pdf", "quickview_chart.pdf"
    else:
        return error("Unsupported chart format.")

    return send_file(io.BytesIO(data), mimetype=mimetype, as_attachment=True, download_name=filename)


if __name__ == "__main__":
    app.run(debug=True)
