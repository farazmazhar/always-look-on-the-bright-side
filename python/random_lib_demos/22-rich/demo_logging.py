"""
rich + logging demo — pretty log records and tracebacks via RichHandler.

Run with:  .venv/bin/python 22-rich/demo_logging.py

rich ships a `logging.Handler` subclass that renders log records with a
Console: colored levels, timestamps, source locations — and beautiful
tracebacks when you log exceptions. Everything still runs through the
STANDARD logging module, so loggers, levels, handlers and filters keep
working exactly as before; only the rendering changes.
"""

import logging

from rich.logging import RichHandler

# ---------------------------------------------------------------------------
# 1. The setup — one handler, everything else is plain stdlib logging
# ---------------------------------------------------------------------------
# format="%(message)s" is the key trick: the stdlib formatter passes the raw
# message through and rich does ALL the rendering (time, level, path, styles).
# A classic "%(asctime)s %(levelname)s" format would make rich decorate
# already-formatted text — i.e. double formatting.
logging.basicConfig(
    level="DEBUG",
    format="%(message)s",
    datefmt="[%X]",
    handlers=[
        RichHandler(
            markup=True,           # allow [bold]...[/bold] tags inside messages
            rich_tracebacks=True,  # render logged exceptions as pretty tracebacks
        )
    ],
    # force=True wipes any handlers configured elsewhere (e.g. inside Jupyter)
    # so this demo always shows exactly its own setup.
    force=True,
)

# The recommended pattern: one module-level logger per module.
log = logging.getLogger("demo")


def show(title: str) -> None:
    log.info("[bold cyan]%s[/bold cyan]", title)


# ---------------------------------------------------------------------------
# 2. All the levels — rendered with colors, time and source location
# ---------------------------------------------------------------------------
show("2. Standard levels")

log.debug("inspecting [bold]%s[/bold]", "payload")   # % args still work
log.info("connected in %.2fs", 0.42)
log.warning("disk usage at %d%%", 93)
log.error("connection to db lost")

# ---------------------------------------------------------------------------
# 3. Tracebacks — log.exception / exc_info render beautifully
# ---------------------------------------------------------------------------
show("3. Logged exceptions become rich tracebacks")

try:
    1 / 0
except ZeroDivisionError:
    # log.exception logs at ERROR with exc_info=True automatically.
    log.exception("boom")


def risky() -> None:
    return {}["missing_key"]  # deliberate KeyError


try:
    risky()
except KeyError:
    log.error("caught in caller", exc_info=True)  # noqa

# ---------------------------------------------------------------------------
# 4. Tuning a handler — every column can be switched off
# ---------------------------------------------------------------------------
show("4. A second logger with a minimal handler")

minimal = logging.getLogger("minimal")
minimal.setLevel(logging.INFO)
minimal.propagate = False  # don't bubble records up to the root handler too
minimal.handlers = [
    RichHandler(
        show_time=False,   # no timestamps
        show_path=False,   # no file:line column
        log_time_format=None,
        markup=True,
    )
]
minimal.info("[green]minimal handler:[/green] no time, no path, just the message")

# ---------------------------------------------------------------------------
# Notes worth remembering
# ---------------------------------------------------------------------------
show("Notes")
logging.getLogger("demo").info(
    "RichHandler renders through a Console, so it degrades gracefully when "
    "output is piped to a file (colors dropped, layout kept)."
)

print("\nDone — stdlib logging API, rich rendering. See RichHandler(show_time,")
print("show_path, show_level, rich_tracebacks, markup, console=...) to tune it.")
