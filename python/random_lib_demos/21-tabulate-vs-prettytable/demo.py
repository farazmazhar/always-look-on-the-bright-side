"""
tabulate vs prettytable — the same data through two table libraries.

Run with:  .venv/bin/python 21-tabulate-vs-prettytable/demo.py

Both turn rows of Python data into aligned text tables, but their style is
opposite: tabulate is ONE function ("give me a string in format X"), while
prettytable is an OBJECT you keep mutating (add rows, re-sort, re-style).
This demo runs the same dataset through both so the trade-off is visible.
"""

import prettytable as pt
import tabulate


def show(title: str) -> None:
    print(f"\n{title}")


# The dataset BOTH libraries will render: parallel lists + a header row.
HEADERS = ["Language", "First release", "Latest", "Use case"]
ROWS = [
    ["Python", 1991, "3.14", "general"],
    ["Rust", 2010, "1.85", "systems"],
    ["Go", 2009, "1.24", "services"],
    ["C", 1972, "C23", "embedded"],
]

# ---------------------------------------------------------------------------
# 1. tabulate in one line
# ---------------------------------------------------------------------------
show("1. tabulate — one function call, done")
print(tabulate.tabulate(ROWS, headers=HEADERS))
print("   ^ default 'simple' format: minimal padding, no borders")

# ---------------------------------------------------------------------------
# 2. tabulate's superpower: 37+ output formats
# ---------------------------------------------------------------------------
show("2. tabulate — the same rows in other tablefmt styles")

for fmt in ["grid", "fancy_grid", "github", "pipe", "rst", "orgtbl", "mediawiki"]:
    print(f"-- tablefmt={fmt!r} " + "-" * 20)
    print(tabulate.tabulate(ROWS, headers=HEADERS, tablefmt=fmt))

print(f"   ...plus html, latex, jira, ... ({len(tabulate.tabulate_formats)} formats in total)")

# ---------------------------------------------------------------------------
# 3. tabulate conveniences
# ---------------------------------------------------------------------------
show("3. tabulate — headers from dicts, float formatting, alignment, index column")

employees = [
    {"name": "Ada", "salary": 1234567.5, "age": 36},
    {"name": "Grace", "salary": 987654.25, "age": 45},
]
# headers="keys" takes the column names from the dict keys automatically.
print(tabulate.tabulate(
    employees,
    headers="keys",
    tablefmt="fancy_grid",
    floatfmt=",.2f",                                # 1,234,567.50-style floats
    colalign=("left", "right", "right"),            # per-column alignment
))

print()
# showindex="always" prepends a row-number column for you.
print(tabulate.tabulate(ROWS, headers=HEADERS, showindex="always", tablefmt="simple"))

# ---------------------------------------------------------------------------
# 4. prettytable — a table OBJECT you keep mutating
# ---------------------------------------------------------------------------
show("4. prettytable — build a table step by step, re-sort it in place")

standings = pt.PrettyTable()
standings.field_names = ["Player", "Score"]
standings.align["Player"] = "l"   # per-column alignment
standings.align["Score"] = "r"
for player, score in [("Ada", 88), ("Linus", 72), ("Grace", 95)]:
    standings.add_row([player, score])
print(standings)

print("   new data arrives -> just add another row and re-sort in place:")
standings.add_row(["Alan", 81])
standings.sortby = "Score"
standings.reversesort = True
print(standings)

# ---------------------------------------------------------------------------
# 5. prettytable — built-in styles and row rules
# ---------------------------------------------------------------------------
show("5. prettytable — TableStyle enum styles and HRuleStyle row separators")

for style in [
    pt.TableStyle.SINGLE_BORDER,
    pt.TableStyle.DOUBLE_BORDER,
    pt.TableStyle.MARKDOWN,
    pt.TableStyle.RST,
]:
    mini = pt.PrettyTable()
    mini.field_names = ["x", "y"]
    mini.add_row([1, 2])
    mini.set_style(style)
    print(mini)
    print()

# hrules controls WHEN horizontal lines are drawn — ALL draws one between
# every row, which makes wide tables much easier to read.
framed = pt.PrettyTable()
framed.field_names = ["a", "b"]
framed.add_rows([[1, 2], [3, 4], [5, 6]])
framed.hrules = pt.HRuleStyle.ALL
print(framed)

# ---------------------------------------------------------------------------
# 6. prettytable — export the same table as HTML / JSON
# ---------------------------------------------------------------------------
show("6. prettytable — export: get_html_string / get_json_string")
print(standings.get_html_string())
print()
print(standings.get_json_string())

# ---------------------------------------------------------------------------
# 7. Decision cheat-sheet
# ---------------------------------------------------------------------------
show("7. Which one should I use?")
print(
    "   tabulate    -> one-shot rendering of data you already have;\n"
    "                  pick it for the 37+ output formats (markdown, rst, html...)\n"
    "   prettytable -> a table object you keep updating (add rows, re-sort);\n"
    "                  pick it for interactive/small apps and its export methods\n"
    "   Both are small, terminal-agnostic, and print-ready."
)

print("\nDone — same data, two philosophies: a function vs an object.")
