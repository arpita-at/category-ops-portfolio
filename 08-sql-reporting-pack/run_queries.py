"""Build the SQLite database, run every query in queries/, write the CSVs.

Standard library only. The database is rebuilt from schema.sql and seed.sql on
every run, so the output cannot drift from the committed SQL, and the whole pack
is one command.

Run:  python3 run_queries.py
      python3 run_queries.py --query 05          # one query by its number
      python3 run_queries.py --rows 10           # wider console preview
"""
import argparse
import csv
import glob
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
QUERIES = os.path.join(HERE, "queries")
OUTPUT = os.path.join(HERE, "output")
DB = os.path.join(OUTPUT, "reporting.db")


def build_database():
    """A fresh database every run. Nothing here is precious."""
    os.makedirs(OUTPUT, exist_ok=True)
    if os.path.exists(DB):
        os.remove(DB)
    conn = sqlite3.connect(DB)
    conn.execute("PRAGMA foreign_keys = ON")
    for name in ("schema.sql", "seed.sql"):
        with open(os.path.join(HERE, name), encoding="utf-8") as fh:
            conn.executescript(fh.read())
    conn.commit()
    return conn


def header(path):
    """The question and the technique out of the comment block at the top."""
    fields = {"title": os.path.basename(path), "Question": "", "Technique": ""}
    current = None
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            if not line.startswith("--"):
                break
            text = line[2:].strip()
            if not text:
                continue
            label = text.split(":", 1)[0] if ":" in text else ""
            if label in ("Question", "Technique", "Note", "Reads"):
                current = label
                if label in fields:
                    fields[label] = text.split(":", 1)[1].strip()
            elif current in fields:
                fields[current] += " " + text          # a wrapped line
            elif current is None and text[0].isdigit():
                fields["title"] = text
    return fields["title"], fields["Question"], fields["Technique"]


def preview(rows, columns, limit, width=118):
    """A readable console table. Numbers right aligned, long text clipped."""
    if not rows:
        return ["    no rows"]
    keep, used = [], 0
    for i, col in enumerate(columns):
        cells = [col] + [fmt_cell(r[i]) for r in rows[:limit]]
        size = min(max(len(c) for c in cells), 26)
        if used + size + 2 > width:
            break
        keep.append((i, col, size))
        used += size + 2
    out = ["    " + "  ".join(col[:size].ljust(size) for _, col, size in keep),
           "    " + "  ".join("-" * size for _, _, size in keep)]
    for row in rows[:limit]:
        cells = []
        for i, _, size in keep:
            text = fmt_cell(row[i])[:size]
            cells.append(text.rjust(size) if isinstance(row[i], (int, float))
                         else text.ljust(size))
        out.append("    " + "  ".join(cells))
    if len(rows) > limit:
        out.append(f"    ... {len(rows) - limit} more rows in the CSV")
    if len(keep) < len(columns):
        out.append(f"    ... {len(columns) - len(keep)} more columns in the CSV")
    return out


def fmt_cell(value):
    if value is None:
        return ""
    if isinstance(value, float):
        return f"{value:,.2f}" if abs(value) >= 1000 else f"{value:,.2f}"
    if isinstance(value, int):
        return f"{value:,}"
    return str(value)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--query", help="run only the query whose file starts with this, "
                                    "for example 05")
    ap.add_argument("--rows", type=int, default=5, help="rows to show per query")
    args = ap.parse_args()

    conn = build_database()
    counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in
              ("dim_cost_centre", "dim_account", "dim_vendor", "dim_calendar",
               "fact_budget", "fact_spend")}
    spend = conn.execute("SELECT SUM(amount) FROM fact_spend").fetchone()[0]
    plan = conn.execute("SELECT SUM(budget_amount) FROM fact_budget").fetchone()[0]

    print("Database rebuilt from schema.sql and seed.sql")
    print("  " + ", ".join(f"{t} {n:,}" for t, n in counts.items()))
    print(f"  FY budget Rs {plan:,.0f}, FY actual Rs {spend:,.0f}, "
          f"variance Rs {spend - plan:,.0f} ({(spend - plan) / plan:.2%} over plan)")
    print("  All of it invented for practice. Nothing comes from a real company.\n")

    files = sorted(glob.glob(os.path.join(QUERIES, "*.sql")))
    if args.query:
        files = [f for f in files if os.path.basename(f).startswith(args.query)]
        if not files:
            print(f"no query file starts with {args.query!r}")
            return 1

    total_rows = 0
    for path in files:
        title, question, technique = header(path)
        with open(path, encoding="utf-8") as fh:
            sql = fh.read()
        try:
            cursor = conn.execute(sql)
        except sqlite3.Error as exc:
            print(f"FAIL  {os.path.basename(path)}: {exc}\n")
            return 1
        columns = [d[0] for d in cursor.description]
        rows = cursor.fetchall()
        total_rows += len(rows)

        out_path = os.path.join(OUTPUT, os.path.basename(path).replace(".sql", ".csv"))
        with open(out_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(columns)
            writer.writerows(rows)

        print(f"{title}")
        print(f"  asks:  {question}")
        print(f"  uses:  {technique}")
        print(f"  {len(rows)} rows, {len(columns)} columns -> "
              f"output/{os.path.basename(out_path)}")
        for line in preview(rows, columns, args.rows):
            print(line)
        print()

    conn.close()
    print(f"{len(files)} queries, {total_rows} rows written to output/")
    print(f"Database left at output/{os.path.basename(DB)} if you want to poke at it "
          f"with sqlite3.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
