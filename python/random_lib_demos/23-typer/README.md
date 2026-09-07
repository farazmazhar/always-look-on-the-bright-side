# typer

**typer** builds command-line interfaces from Python **type hints**. It sits on
top of click: parameters become CLI arguments/options, types become validators
and converters, docstrings become help text, and a multi-command app is just a
few plain functions decorated with `@app.command()`.

## Why use it?

- Hand-writing argparse/click boilerplate is repetitive; typer infers it from
  signatures.
- Type hints = automatic conversion and validation (`int`, `bool` flags,
  `Enum` choices, numeric ranges).
- Built on click → battle-tested parsing, shell completion, subcommands.
- Pretty help output (typer renders it with rich) and easy in-process testing
  via `CliRunner`.

## Key features

- `@app.command()` — turn functions into CLI commands.
- `typer.Argument` / `typer.Option` with defaults, `help=`, `prompt=`,
  `min=`/`max=` ranges.
- The recommended **Annotated style**:
  `name: Annotated[str, typer.Option(help="...")]`.
- `Enum` parameters become the only accepted choices.
- Interactive helpers: `typer.confirm`, `typer.echo`, `typer.secho`, `typer.Exit`.
- `typer.testing.CliRunner` — invoke the app in-process, exactly like tests do.

## Install

```bash
pip install typer
```

Demos target **typer 0.27.2** (the version installed in this repo's `.venv`;
it pulls in `click` under the hood).

## Use cases

- Dev tools and internal CLIs (deploy scripts, data pipelines, generators).
- Git/docker-style apps with subcommands (`app users add ...`).
- Interactive setup wizards (prompts, confirmations, validation).
- Testable CLI apps — invoke commands in-process without a shell.

## Things you can achieve

- A multi-command CLI where every command is a plain typed function.
- Self-validating options: `--shots` restricted to 1..5, `--flavor` limited to
  an `Enum`.
- Interactive prompts/confirmations with zero extra libraries.
- Generated `--help` pages from signatures and docstrings.

## How to run this demo

- **No arguments** (repo convention): `.venv/bin/python 23-typer/demo.py` runs
  a scripted `CliRunner` walkthrough (help pages, a valid run, a validation
  error, and an interactive run with piped input).
- **With arguments** you drive the *real* CLI, e.g.:

  ```bash
  .venv/bin/python 23-typer/demo.py --help
  .venv/bin/python 23-typer/demo.py greet Faraz --shout
  .venv/bin/python 23-typer/demo.py order --flavor mocha --shots 3
  ```

## References

- Docs: https://typer.tiangolo.com/
- click (the engine underneath): https://click.palletsprojects.com/
