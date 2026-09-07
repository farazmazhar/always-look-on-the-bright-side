"""
rich demo — beautiful terminal output from plain Python.

Run with:  .venv/bin/python 22-rich/demo.py

rich auto-detects whether you are on a real terminal; when output is piped
(or captured) it silently drops the colors instead of breaking. Run it in a
terminal to see the full experience.
"""

import time

from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.progress import track
from rich.rule import Rule
from rich.syntax import Syntax
from rich.table import Table
from rich.tree import Tree

console = Console()


def show(title: str) -> None:
    # rich's version of a section header: a full-width horizontal rule.
    console.print(Rule(title))


# ---------------------------------------------------------------------------
# 1. Console + inline markup
# ---------------------------------------------------------------------------
show("1. Console, markup, and automatic highlighting")

console.print(
    "[bold magenta]rich[/bold magenta] makes the terminal "
    "[italic green]beautiful[/italic green] — no ANSI escape codes needed."
)
# Rich scans plain text and highlights numbers, booleans, strings, URLs...
console.print("Auto-highlighting: [1, 2, 3], True, 3.14, 'hello', https://rich.readthedocs.io")

# ---------------------------------------------------------------------------
# 2. Panels and box styles
# ---------------------------------------------------------------------------
show("2. Panels with box styles")

console.print(
    Panel.fit(
        "Panels frame content and adapt to the terminal width.",
        title="Panel.fit",
        subtitle="shrink-to-fit",
        border_style="cyan",
    )
)
console.print(Panel("The [bold]box[/bold] argument picks the border characters.", box=box.DOUBLE))

# ---------------------------------------------------------------------------
# 3. Tables
# ---------------------------------------------------------------------------
show("3. Tables with per-column justification")

table = Table(title="Package stats (invented for the demo)", box=box.ROUNDED, header_style="bold cyan")
table.add_column("Package", style="magenta", justify="left")
table.add_column("Version", justify="center")
table.add_column("Downloads/day", justify="right")
table.add_row("rich", "15.0.0", "12,345,678")
table.add_row("typer", "0.27.2", "8,765,432")
table.add_row("tinydb", "4.9.0", "1,234,567")
table.caption = "Numbers are fake — layout is real"
console.print(table)

# ---------------------------------------------------------------------------
# 4. Trees
# ---------------------------------------------------------------------------
show("4. Trees — render nested data (folders, org charts...)")

tree = Tree("random_lib_demos")
for folder in ["01-pydantic", "21-tabulate-vs-prettytable", "22-rich"]:
    branch = tree.add(f"[bold]{folder}[/bold]")
    branch.add("README.md")
    branch.add("demo.py")
console.print(tree)

# ---------------------------------------------------------------------------
# 5. Columns — several renderables side by side
# ---------------------------------------------------------------------------
show("5. Columns — side-by-side layout")

cards = [
    Panel(f"[bold]{name}[/bold]\nstatus: ok", width=26, border_style="green")
    for name in ["tabulate", "prettytable", "tinydb"]
]
console.print(Columns(cards))

# ---------------------------------------------------------------------------
# 6. Syntax highlighting
# ---------------------------------------------------------------------------
show("6. Syntax — highlighted code via Pygments")

snippet = '''\
def heapify(data: list) -> None:
    """Turn a list into a min-heap, in place."""
    for i in reversed(range(len(data) // 2)):
        _sift_down(data, i)
'''
console.print(Syntax(snippet, "python", theme="monokai", line_numbers=True))

# ---------------------------------------------------------------------------
# 7. Markdown rendering
# ---------------------------------------------------------------------------
show("7. Markdown — rendered right in the terminal")

console.print(
    Markdown(
        "# Release notes\n"
        "- **new**: tree and columns widgets\n"
        "- *fixed*: box style fallback\n"
        "- install with `pip install rich`\n"
    )
)

# ---------------------------------------------------------------------------
# 8. Progress bars
# ---------------------------------------------------------------------------
show("8. track() — a one-line progress bar")

for _ in track(range(20), description="Processing..."):
    time.sleep(0.02)  # pretend to work

# ---------------------------------------------------------------------------
# 9. Spinner
# ---------------------------------------------------------------------------
show("9. console.status — a spinner for unknown durations")

with console.status("Thinking...", spinner="dots"):
    time.sleep(1.0)
console.print("[green]Done![/green]")

print("\nDone — note how everything above degrades gracefully when piped to a file.")
