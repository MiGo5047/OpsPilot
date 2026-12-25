"""Import pipeline: Polars validates and normalises, DuckDB profiles the clean data.

Pure functions here (no DB, no storage) so they are easy to test.
"""

import io
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import duckdb
import polars as pl

REQUIRED = ("sku", "name")
OPTIONAL = ("category", "unit", "unit_cost", "reorder_point", "quantity")
MAX_ROWS = 10_000
SKU_PATTERN = r"^[A-Za-z0-9._-]{1,64}$"


class ImportFileError(Exception):
    """The file as a whole cannot be processed."""


@dataclass
class ValidationResult:
    valid: pl.DataFrame
    errors: list[dict[str, Any]]
    rows_total: int


def parse_and_validate(data: bytes) -> ValidationResult:
    try:
        raw = pl.read_csv(io.BytesIO(data), infer_schema=False, truncate_ragged_lines=True)
    except Exception as e:
        raise ImportFileError(f"Could not read CSV: {e}") from e

    raw = raw.rename({c: c.strip().lower().replace(" ", "_") for c in raw.columns})
    missing = [c for c in REQUIRED if c not in raw.columns]
    if missing:
        raise ImportFileError(f"Missing required column(s): {', '.join(missing)}")
    if raw.height > MAX_ROWS:
        raise ImportFileError(f"File has {raw.height} rows; the limit is {MAX_ROWS}")
    for col in OPTIONAL:
        if col not in raw.columns:
            raw = raw.with_columns(pl.lit(None, dtype=pl.String).alias(col))

    df = (
        raw.select([*REQUIRED, *OPTIONAL])
        .with_row_index("line", offset=2)  # line 1 is the header
        .with_columns(pl.col(pl.String).str.strip_chars())
        .with_columns(
            pl.when(pl.col(c) == "").then(None).otherwise(pl.col(c)).alias(c)
            for c in (*REQUIRED, *OPTIONAL)
        )
        .with_columns(
            pl.col("unit_cost").cast(pl.Float64, strict=False).alias("unit_cost_n"),
            pl.col("reorder_point").cast(pl.Int64, strict=False).alias("reorder_point_n"),
            pl.col("quantity").cast(pl.Int64, strict=False).alias("quantity_n"),
        )
    )

    checks: list[tuple[str, pl.Expr]] = [
        ("sku is required", pl.col("sku").is_null()),
        ("sku has invalid characters", ~pl.col("sku").str.contains(SKU_PATTERN).fill_null(True)),
        ("name is required", pl.col("name").is_null()),
        (
            "unit_cost is not a number",
            pl.col("unit_cost").is_not_null() & pl.col("unit_cost_n").is_null(),
        ),
        ("unit_cost is negative", pl.col("unit_cost_n") < 0),
        (
            "reorder_point is not a whole number",
            pl.col("reorder_point").is_not_null() & pl.col("reorder_point_n").is_null(),
        ),
        ("reorder_point is negative", pl.col("reorder_point_n") < 0),
        (
            "quantity is not a whole number",
            pl.col("quantity").is_not_null() & pl.col("quantity_n").is_null(),
        ),
        ("quantity is negative", pl.col("quantity_n") < 0),
        ("duplicate sku in file", pl.col("sku").is_not_null() & pl.col("sku").is_duplicated()),
    ]
    flagged = df.with_columns(
        pl.concat_list(
            [
                pl.when(expr.fill_null(False)).then(pl.lit(msg)).otherwise(None)
                for msg, expr in checks
            ]
        )
        .list.drop_nulls()
        .alias("problems")
    )

    bad = flagged.filter(pl.col("problems").list.len() > 0).sort("line")
    errors = [
        {"line": int(r["line"]), "sku": r["sku"], "problems": list(r["problems"])}
        for r in bad.select("line", "sku", "problems").head(200).iter_rows(named=True)
    ]
    valid = (
        flagged.filter(pl.col("problems").list.len() == 0)
        .sort("line")  # streaming engines do not guarantee order; always sort explicitly
        .select(
            "sku",
            "name",
            "category",
            "unit",
            pl.col("unit_cost_n").alias("unit_cost"),
            pl.col("reorder_point_n").alias("reorder_point"),
            pl.col("quantity_n").alias("quantity"),
        )
    )
    return ValidationResult(valid=valid, errors=errors, rows_total=raw.height)


def to_parquet(df: pl.DataFrame) -> bytes:
    buf = io.BytesIO()
    df.write_parquet(buf)
    return buf.getvalue()


def profile(parquet_bytes: bytes) -> dict[str, Any]:
    """Analytical summary of the cleaned import, computed by an embedded DuckDB."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "rows.parquet"
        path.write_bytes(parquet_bytes)
        con = duckdb.connect(":memory:")
        try:
            # Register the file through the API: no path ever appears inside SQL text.
            con.read_parquet(path.as_posix()).create_view("import_rows")
            totals = con.execute(
                "SELECT count(*), coalesce(sum(quantity), 0), "
                "coalesce(sum(quantity * coalesce(unit_cost, 0)), 0) FROM import_rows"
            ).fetchone()
            by_cat = con.execute(
                "SELECT coalesce(category, 'General') AS category, count(*) AS products, "
                "coalesce(sum(quantity), 0) AS units, "
                "round(coalesce(sum(quantity * coalesce(unit_cost, 0)), 0), 2) AS value "
                "FROM import_rows GROUP BY 1 ORDER BY value DESC"
            ).fetchall()
        finally:
            con.close()
    assert totals is not None
    return {
        "rows": int(totals[0]),
        "units": int(totals[1]),
        "value": round(float(totals[2]), 2),
        "by_category": [
            {"category": c, "products": int(p), "units": int(u), "value": float(v)}
            for c, p, u, v in by_cat
        ],
    }
