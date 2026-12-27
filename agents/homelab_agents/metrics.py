"""Free-form metric lookups, kept small enough for free-tier context limits."""

from .health import Query

MAX_ROWS = 40


def metrics_table(query: Query, promql: str) -> str:
    try:
        samples = query(promql)
    except (OSError, ValueError) as error:
        return f"Query failed: {error}"
    if not samples:
        return "No data: the metric may not exist, or nothing matched"
    rows = [f"{' '.join(f'{k}={v}' for k, v in labels.items())} => {value:g}" for labels, value in samples[:MAX_ROWS]]
    if len(samples) > MAX_ROWS:
        rows.append(f"... {len(samples) - MAX_ROWS} more rows; aggregate or filter the query")
    return "\n".join(rows)
