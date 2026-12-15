"""Check snowflake/semantic_view.sql against the DuckDB build, without a Snowflake account.

The semantic view can only be created on Snowflake, but every expression in it is plain SQL over
the marts. This script parses the definition and, against llm_usage.duckdb (run `make build` first):

1. checks each logical table maps to a mart that exists and that its primary key is unique;
2. evaluates every fact and dimension expression on the table's rows;
3. evaluates every metric overall and grouped by each of its table's dimensions;
4. reconciles total cost and request count with agg_daily_feature_cost (a different mart).

It exits non-zero on any failure, so CI catches a renamed or dropped mart column. With --markdown
it prints the overall value of each metric, for the README.

    python scripts/check_semantic_view.py [--db llm_usage.duckdb] [--markdown]
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DEFINITION = ROOT / "snowflake" / "semantic_view.sql"
SECTIONS = ("tables", "relationships", "facts", "dimensions", "metrics")


@dataclass
class LogicalTable:
    alias: str
    mart: str
    primary_key: list[str]
    facts: dict[str, str] = field(default_factory=dict)
    dimensions: dict[str, str] = field(default_factory=dict)
    metrics: dict[str, str] = field(default_factory=dict)


def strip_comments(sql: str) -> str:
    return "\n".join(line.split("--", 1)[0] if not line.lstrip().startswith("comment") else line for line in sql.splitlines())


def section_bodies(sql: str) -> dict[str, str]:
    """The text inside the parentheses after each top-level section keyword."""
    bodies: dict[str, str] = {}
    lower = sql.lower()
    for name in SECTIONS:
        m = re.search(rf"^\s*{name}\s*\(", lower, re.MULTILINE)
        if not m:
            continue
        depth, i, in_quote = 1, m.end(), False
        while depth:
            ch = sql[i]
            if ch == "'":
                in_quote = not in_quote
            elif not in_quote:
                depth += {"(": 1, ")": -1}.get(ch, 0)
            i += 1
        bodies[name] = sql[m.end() : i - 1]
    return bodies


def split_entries(body: str) -> list[str]:
    """Split on commas at parenthesis depth 0 and outside string literals."""
    entries, depth, in_quote, start = [], 0, False, 0
    for i, ch in enumerate(body):
        if ch == "'":
            in_quote = not in_quote
        elif not in_quote:
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
            elif ch == "," and depth == 0:
                entries.append(body[start:i])
                start = i + 1
    entries.append(body[start:])
    return [e.strip() for e in entries if e.strip()]


ENTRY = re.compile(
    r"^(?P<alias>\w+)\.(?P<name>\w+)\s+as\s+(?P<expr>.+?)(?=\s+with\s+synonyms|\s+comment\s*=|$)",
    re.IGNORECASE | re.DOTALL,
)
TABLE = re.compile(
    r"^(?P<alias>\w+)\s+as\s+[\w.]*?(?P<mart>\w+)\s+primary\s+key\s*\((?P<pk>[^)]*)\)", re.IGNORECASE | re.DOTALL
)


def parse(sql: str) -> dict[str, LogicalTable]:
    bodies = section_bodies(strip_comments(sql))
    tables: dict[str, LogicalTable] = {}
    for entry in split_entries(bodies["tables"]):
        m = TABLE.match(entry)
        if not m:
            raise ValueError(f"cannot parse logical table: {entry[:80]!r}")
        pk = [c.strip() for c in m["pk"].split(",")]
        tables[m["alias"]] = LogicalTable(m["alias"], m["mart"], pk)
    for kind in ("facts", "dimensions", "metrics"):
        for entry in split_entries(bodies.get(kind, "")):
            m = ENTRY.match(entry)
            if not m:
                raise ValueError(f"cannot parse {kind} entry: {entry[:80]!r}")
            table = tables[m["alias"]]
            bucket: dict[str, str] = getattr(table, kind)
            if m["name"] in table.facts or m["name"] in table.dimensions or m["name"] in table.metrics:
                raise ValueError(f"duplicate name {m['alias']}.{m['name']}")
            bucket[m["name"]] = " ".join(m["expr"].split())
    return tables


def logical_cte(con: duckdb.DuckDBPyConnection, t: LogicalTable) -> str:
    """The logical table as a CTE: mart columns, with facts and dimensions computed as columns."""
    cols = {r[0] for r in con.execute(f"describe {t.mart}").fetchall()}
    derived = {**t.facts, **t.dimensions}
    keep = [c for c in sorted(cols) if c not in derived]
    exprs = [f'"{c}"' for c in keep] + [f"{expr} as {name}" for name, expr in derived.items()]
    return f"{t.alias} as (select {', '.join(exprs)} from {t.mart})"


def check(db: Path) -> tuple[list[str], list[tuple[str, float | None]]]:
    con = duckdb.connect(str(db), read_only=True)
    tables = parse(DEFINITION.read_text())
    failures: list[str] = []
    overall: list[tuple[str, float | None]] = []

    def run(sql: str, what: str) -> list[tuple] | None:
        try:
            return con.execute(sql).fetchall()
        except duckdb.Error as exc:
            failures.append(f"{what}: {exc}".splitlines()[0])
            return None

    for t in tables.values():
        if run(f"select 1 from {t.mart} limit 1", f"{t.alias}: mart {t.mart}") is None:
            continue
        pk = ", ".join(t.primary_key)
        dupes = run(f"select count(*) from (select {pk} from {t.mart} group by {pk} having count(*) > 1)", f"{t.alias} pk")
        if dupes and dupes[0][0]:
            failures.append(f"{t.alias}: primary key ({pk}) has {dupes[0][0]} duplicate values in {t.mart}")
        for name, expr in {**t.facts, **t.dimensions}.items():
            run(f"select {expr} from {t.mart} as {t.alias} limit 5", f"{t.alias}.{name}")
        cte = logical_cte(con, t)
        for name, expr in t.metrics.items():
            rows = run(f"with {cte} select {expr} from {t.alias}", f"{t.alias}.{name}")
            if rows is not None:
                overall.append((f"{t.alias}.{name}", rows[0][0]))
            for dim in t.dimensions:
                run(
                    f"with {cte} select {t.alias}.{dim}, {expr} from {t.alias} group by 1",
                    f"{t.alias}.{name} by {dim}",
                )

    values = dict(overall)
    agg = con.execute("select sum(cost_usd), sum(requests) from agg_daily_feature_cost").fetchone()
    assert agg is not None
    if values.get("requests.ai_cost_usd") is None or abs(values["requests.ai_cost_usd"] - agg[0]) > 1e-6:
        failures.append(f"requests.ai_cost_usd {values.get('requests.ai_cost_usd')} != agg_daily_feature_cost {agg[0]}")
    if values.get("requests.llm_requests") != agg[1]:
        failures.append(f"requests.llm_requests {values.get('requests.llm_requests')} != agg_daily_feature_cost {agg[1]}")
    return failures, overall


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=ROOT / "llm_usage.duckdb")
    ap.add_argument("--markdown", action="store_true", help="print each metric's overall value as a table")
    args = ap.parse_args()
    if not args.db.exists():
        print(f"{args.db} not found: run `make build` first", file=sys.stderr)
        return 2
    tables = parse(DEFINITION.read_text())
    failures, overall = check(args.db)
    n = {k: sum(len(getattr(t, k)) for t in tables.values()) for k in ("facts", "dimensions", "metrics")}
    print(
        f"semantic view: {len(tables)} tables, {n['facts']} facts, {n['dimensions']} dimensions, "
        f"{n['metrics']} metrics checked against {args.db.name}"
    )
    if args.markdown:
        print("\n| Metric | Value (all data) |\n|---|---:|")
        for name, value in overall:
            print(f"| `{name}` | {value:,.4f} |" if isinstance(value, float) else f"| `{name}` | {value:,} |")
    for f in failures:
        print(f"FAIL {f}", file=sys.stderr)
    if not failures:
        print("OK: every expression evaluates, primary keys are unique, cost and requests reconcile")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
