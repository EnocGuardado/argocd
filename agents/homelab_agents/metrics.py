"""Free-form metric lookups, kept small enough for free-tier context limits."""

from .health import Query

MAX_ROWS = 40


def metrics_table(query: Query, promql: str) -> str:
    samples = query(promql)
    rows = [f"{' '.join(f'{k}={v}' for k, v in labels.items())} => {value:g}" for labels, value in samples[:MAX_ROWS]]
    if len(samples) > MAX_ROWS:
        rows.append(f"... {len(samples) - MAX_ROWS} more rows; aggregate or filter the query")
    return "\n".join(rows)
