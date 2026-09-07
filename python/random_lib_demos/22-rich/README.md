# rich

**rich** makes terminal output beautiful: colors and styles, tables, panels,
trees, progress bars, spinners, syntax highlighting, markdown rendering and
pretty tracebacks — all from plain Python calls. It auto-detects terminal
capabilities and degrades gracefully when output is piped or captured.

## Why use it?

- `print()` is plain text; rich adds layout, color and structure with a tiny,
  consistent API.
- Great CLI UX: progress bars, spinners and panels keep users informed during
  long tasks.
- Zero configuration: works out of the box and respects non-tty output (piping
  `demo.py` to a file just drops the colors instead of breaking).

## Key features

- `Console` — the entry point; detects terminal size and color support.
- Markup: `[bold red]...[/bold red]` inline styles; numbers/data structures are
  auto-highlighted.
- Layout: `Table`, `Panel` (with `box` styles), `Tree`, `Columns`, `Rule`.
- Progress: `track(...)` helper and full-featured `Progress` bars;
  `console.status(...)` spinners.
- `Syntax` — code highlighting (via Pygments); `Markdown` — render markdown in
  the terminal.
- `console.inspect(...)`, rich tracebacks, and `Live` displays that update in
  place.
- `rich.logging.RichHandler` — render stdlib `logging` records (levels, times,
  tracebacks) through a Console — see `demo_logging.py`.

## Install

```bash
pip install rich
```

Demos target **rich 15.0.0** (the version installed in this repo's `.venv`).

## Use cases

- CLIs and dev tools: styled output, tables, progress, pretty JSON.
- Long-running scripts: progress bars and spinners instead of silence.
- Terminal documentation: render markdown changelogs or help text.
- Debugging: pretty-tracebacks and `inspect` for objects.

## Things you can achieve

- A dashboard-style console report built from panels, rules and tables.
- File/batch processing loops with a live progress bar (`track`).
- A mini changelog viewer that renders markdown.
- Highlighted code snippets in terminal tutorials or REPL demos.

## References

- Docs: https://rich.readthedocs.io/
- GitHub: https://github.com/Textualize/rich
