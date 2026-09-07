# tabulate vs prettytable

Both libraries solve the same job — turning rows of Python data into neatly
aligned **text tables** for the terminal — but with opposite philosophies:

- **tabulate** is a single *function*: give it rows + headers, get back a
  formatted string. Its superpower is the **37+ output formats** (`grid`,
  `github`, `pipe`, `rst`, `mediawiki`, `html`, `latex`, ...), which makes it
  the default choice when you need to *render* data into a specific markup.
- **prettytable** is an *object*: build a `PrettyTable` row by row, then sort,
  align, re-style and re-render it on demand. It is the better choice when the
  table is a living thing (add rows, re-sort by a column, export later).

This folder contains **one demo that runs the same dataset through both
libraries** so you can compare the code and the output side by side.

## Why use it? (and which one?)

- Quick "print this list of dicts nicely" → `tabulate`, one line.
- Need a table in Markdown / RST / MediaWiki / LaTeX / HTML docs → `tabulate`
  has a `tablefmt` for each.
- Need an interactive table you keep mutating (add rows, re-sort, filter) →
  `prettytable`.
- Need HTML or JSON export of the same table → both can (`tabulate` via
  `tablefmt="html"`, `prettytable` via `get_html_string()` / `get_json_string()`).

## Install

```bash
pip install tabulate prettytable
```

Demos target **tabulate 0.10.0** and **prettytable 3.18.0** (the versions
installed in this repo's `.venv`).

## Key features

tabulate:

- One call: `tabulate(rows, headers=..., tablefmt=...)` → `str`.
- 37+ `tablefmt` styles: `simple`, `grid`, `fancy_grid`, `github`, `pipe`,
  `rst`, `orgtbl`, `mediawiki`, `html`, `latex`, `jira`, ...
- Number formatting: `floatfmt`, `intfmt`, `disable_numparse`.
- Alignment: `colalign`, `stralign` / `numalign`.
- `showindex` — inject an index column automatically.
- `headers="keys"` — take column names from a list of dicts.

prettytable:

- Object API: `field_names`, `add_row` / `add_rows`, `del_row`, `clear_rows`.
- Sorting: `sortby` + `reversesort` (re-sorts the rendered table in place).
- Alignment: global `align` or per-column (`table.align["col"] = "l"`).
- Predefined styles via the `TableStyle` enum (`SINGLE_BORDER`,
  `DOUBLE_BORDER`, `MARKDOWN`, `RST`, `ORGMODE`, `MSWORD_FRIENDLY`, ...).
- Row-separator control via the `HRuleStyle` enum (`t.hrules = HRuleStyle.ALL`).
- Export: `get_string()`, `get_html_string()`, `get_json_string()`.

## Use cases

- CLI tools and scripts that print tabular results (query results, standings,
  inventory, diff tables).
- Generating documentation tables in the exact markup you need.
- Small interactive apps that build and re-sort a table on screen.
- Debugging: dump comparison data in a readable grid.

## Things you can achieve

- Render one dataset as a grid, a GitHub markdown table, and HTML — three
  calls to one function (tabulate).
- A standings table that re-sorts itself by any column with a single
  attribute assignment (prettytable).
- An informed choice between the two libraries — which is exactly what
  `demo.py` produces.

## References

- tabulate (PyPI): https://pypi.org/project/tabulate/
- prettytable docs: https://prettytable.readthedocs.io/
