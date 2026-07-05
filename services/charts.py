"""Generate matplotlib/seaborn charts from a DataFrame and return image bytes."""
import io
import matplotlib
matplotlib.use("Agg")  # no display backend needed on the server
import matplotlib.pyplot as plt
import seaborn as sns

sns.set_theme(style="whitegrid")
ACCENT_PALETTE = ["#1A7A6E", "#2A9D8F", "#5BBFB5", "#0D1E1C", "#6B8C88", "#A8D5CE"]


def generate_chart(df, chart_type, x=None, y=None, hue=None):
    """Build a matplotlib Figure for the requested chart type.

    Raises ValueError with a friendly message if the request doesn't make
    sense (e.g. missing column, wrong type).
    """
    fig, ax = plt.subplots(figsize=(8, 5))
    hue = hue or None

    try:
        if chart_type == "histogram":
            _require(x, "Choose a column for the X axis.")
            sns.histplot(data=df, x=x, hue=hue, ax=ax, palette=ACCENT_PALETTE, kde=True)

        elif chart_type == "scatter":
            _require(x and y, "Choose both an X and Y axis.")
            sns.scatterplot(data=df, x=x, y=y, hue=hue, ax=ax, palette=ACCENT_PALETTE)

        elif chart_type == "line":
            _require(x and y, "Choose both an X and Y axis.")
            sns.lineplot(data=df, x=x, y=y, hue=hue, ax=ax, palette=ACCENT_PALETTE)

        elif chart_type == "bar":
            _require(x and y, "Choose both an X and Y axis.")
            sns.barplot(data=df, x=x, y=y, hue=hue, ax=ax, palette=ACCENT_PALETTE)

        elif chart_type == "barh":
            _require(x and y, "Choose both an X and Y axis.")
            sns.barplot(data=df, x=y, y=x, hue=hue, ax=ax, orient="h", palette=ACCENT_PALETTE)

        elif chart_type == "pie":
            _require(x and y, "Choose a labels column (X) and a values column (Y).")
            grouped = df.groupby(x)[y].sum()
            ax.pie(grouped.values, labels=grouped.index.astype(str), autopct="%1.1f%%",
                   colors=ACCENT_PALETTE)
            ax.set_ylabel("")

        elif chart_type == "box":
            _require(y, "Choose a column for the Y axis.")
            sns.boxplot(data=df, x=x, y=y, hue=hue, ax=ax, palette=ACCENT_PALETTE)

        elif chart_type == "heatmap":
            numeric_df = df.select_dtypes(include="number")
            _require(numeric_df.shape[1] >= 2, "Need at least two numeric columns for a correlation heatmap.")
            sns.heatmap(numeric_df.corr(), annot=True, fmt=".2f", cmap="crest", ax=ax)

        elif chart_type == "count":
            _require(x, "Choose a column for the X axis.")
            sns.countplot(data=df, x=x, hue=hue, ax=ax, palette=ACCENT_PALETTE)

        else:
            raise ValueError(f"Unknown chart type: {chart_type}")

        if x and chart_type not in ("pie", "heatmap"):
            ax.set_xlabel(x)
            plt.xticks(rotation=30, ha="right")
        if y and chart_type not in ("pie", "heatmap"):
            ax.set_ylabel(y)

        fig.tight_layout()
        return fig

    except ValueError:
        plt.close(fig)
        raise
    except Exception as exc:
        plt.close(fig)
        raise ValueError(f"Could not build that chart: {exc}")


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def figure_to_bytes(fig, image_format="png"):
    """Render a matplotlib Figure to bytes in the given format, then close it."""
    buffer = io.BytesIO()
    fig.savefig(buffer, format=image_format, bbox_inches="tight", dpi=150)
    plt.close(fig)
    buffer.seek(0)
    return buffer.read()
