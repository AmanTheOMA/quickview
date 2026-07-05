"""Generate summary statistics and JSON-safe previews of a DataFrame."""
import numpy as np
import pandas as pd


def df_to_records(df):
    """Convert a DataFrame to a list of dicts that is safe to JSON-encode.

    Replaces NaN/NaT with None and casts numpy scalar types to native
    Python types, since Flask's jsonify can't handle either directly.
    """
    clean = df.astype(object).where(pd.notnull(df), None)
    records = clean.to_dict(orient="records")
    for row in records:
        for key, value in row.items():
            if isinstance(value, (np.integer,)):
                row[key] = int(value)
            elif isinstance(value, (np.floating,)):
                row[key] = float(value)
            elif isinstance(value, (np.bool_,)):
                row[key] = bool(value)
            elif isinstance(value, (pd.Timestamp,)):
                row[key] = str(value)
    return records


def get_overview(df):
    """Shape, columns, dtypes, memory usage, missing values, duplicates."""
    return {
        "rows": int(df.shape[0]),
        "columns": int(df.shape[1]),
        "column_names": list(df.columns.astype(str)),
        "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
        "memory_usage_bytes": int(df.memory_usage(deep=True).sum()),
        "missing_values": {col: int(n) for col, n in df.isnull().sum().items()},
        "total_missing": int(df.isnull().sum().sum()),
        "duplicate_rows": int(df.duplicated().sum()),
        "unique_counts": {col: int(n) for col, n in df.nunique().items()},
    }


def get_describe(df):
    """describe() statistics, transposed so each row is a column."""
    described = df.describe(include="all").transpose()
    described = described.astype(object).where(pd.notnull(described), None)
    result = []
    for column_name, row in described.iterrows():
        entry = {"column": str(column_name)}
        entry.update({str(k): (None if v is None else str(v)) for k, v in row.items()})
        result.append(entry)
    return result


def get_preview(df, mode="head", n=10):
    """Return a slice of the DataFrame as JSON-safe records."""
    n = max(1, min(int(n), len(df))) if len(df) else 0
    if mode == "tail":
        subset = df.tail(n)
    elif mode == "sample":
        subset = df.sample(n=n) if n else df.head(0)
    else:
        subset = df.head(n)
    return df_to_records(subset)
