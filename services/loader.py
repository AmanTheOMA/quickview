"""Load an uploaded file (CSV, XLSX, or JSON) into a pandas DataFrame.

The uploaded file is read straight from memory (via the request stream) and
is never written to disk, so there is nothing to clean up afterwards.
"""
import io
import pandas as pd

ALLOWED_EXTENSIONS = {"csv", "xlsx", "json"}


def get_extension(filename):
    """Return the lowercase file extension, or '' if there isn't one."""
    if "." not in filename:
        return ""
    return filename.rsplit(".", 1)[1].lower()


def is_allowed_file(filename):
    return get_extension(filename) in ALLOWED_EXTENSIONS


def load_dataframe(file_storage):
    """Read an uploaded file into a DataFrame based on its extension.

    Raises ValueError with a friendly message if the file can't be parsed.
    """
    extension = get_extension(file_storage.filename)
    raw_bytes = file_storage.read()

    try:
        if extension == "csv":
            df = pd.read_csv(io.BytesIO(raw_bytes))
        elif extension == "xlsx":
            df = pd.read_excel(io.BytesIO(raw_bytes), engine="openpyxl")
        elif extension == "json":
            df = pd.read_json(io.BytesIO(raw_bytes))
        else:
            raise ValueError(f"Unsupported file type: .{extension}")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"Could not read the file — it may be malformed. ({exc})")

    if df.empty:
        raise ValueError("The uploaded file has no data.")

    return df
