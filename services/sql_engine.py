"""Run user-written SQL queries against the in-memory DataFrame via DuckDB."""
import duckdb


def run_query(df, query):
    """Execute a SQL query against `df` (available as the table `df`).

    Returns (result_df, error_message). Exactly one of the two is None.
    """
    if not query or not query.strip():
        return None, "Write a SQL query first."

    try:
        connection = duckdb.connect(database=":memory:")
        connection.register("df", df)
        result = connection.execute(query).fetchdf()
        connection.close()
        return result, None
    except Exception as exc:
        return None, friendly_error(str(exc))


def friendly_error(raw_message):
    """Trim DuckDB's verbose error text down to the useful part."""
    first_line = raw_message.strip().split("\n")[0]
    return first_line
