"""
typer demo — CLIs from type hints, with (almost) zero boilerplate.

Run with no args:  .venv/bin/python 23-typer/demo.py
    -> scripted walkthrough via CliRunner (no shell arguments needed)

Run with args (the REAL CLI, typer parses your argv):
    .venv/bin/python 23-typer/demo.py --help
    .venv/bin/python 23-typer/demo.py greet Faraz --shout
    .venv/bin/python 23-typer/demo.py order --flavor mocha --shots 3
"""

import sys
from enum import Enum
from typing import Annotated

import typer
from typer.testing import CliRunner

# One Typer() = one CLI app. Each @app.command() function becomes a subcommand.
app = typer.Typer(help="Coffee-shop CLI: demo commands for the typer library.")


class Flavor(str, Enum):
    """Enum members become the ONLY accepted values for the option."""

    latte = "latte"
    espresso = "espresso"
    mocha = "mocha"


@app.command()
def greet(
    name: Annotated[str, typer.Argument(help="Who should be greeted.")],
    shout: Annotated[bool, typer.Option("--shout", help="Yell the greeting.")] = False,
):
    """Greet someone (a bool option becomes a --flag)."""
    message = f"Hello, {name}!"
    typer.secho(message.upper() if shout else message, fg=typer.colors.GREEN)


@app.command()
def order(
    flavor: Annotated[Flavor, typer.Option(help="Coffee flavor (enum-validated).")],
    shots: Annotated[int, typer.Option(min=1, max=5, help="Extra shots, 1-5.")] = 1,
    loyalty: Annotated[bool, typer.Option(prompt="Loyalty member?")] = False,
):
    """Order a coffee (shows enums, ranges and interactive prompts)."""
    typer.echo(f"One {flavor.value} with {shots} extra shot(s).")
    if loyalty:
        typer.echo("Loyalty stamp added!")
    else:
        if typer.confirm("Would you like to join the loyalty program?"):
            typer.echo("Welcome aboard!")
        else:
            typer.echo("Maybe next time.")


def show(title: str) -> None:
    print(f"\n{title}")


def main() -> None:
    if len(sys.argv) > 1:
        # Real CLI mode: typer parses OUR argv, exactly like an installed script.
        app()
        return

    # Demo mode: invoke the same app in-process with CliRunner — the same tool
    # you would use in unit tests. No subprocess, no shell, deterministic.
    runner = CliRunner()

    show("1. Help pages are GENERATED from signatures + docstrings")
    result = runner.invoke(app, ["--help"], prog_name="coffee")
    print(result.output)
    result = runner.invoke(app, ["order", "--help"], prog_name="coffee")
    print(result.output)

    show("2. A normal run: types converted, defaults applied")
    result = runner.invoke(app, ["greet", "Faraz", "--shout"], prog_name="coffee")
    print(result.output, end="")

    show("3. Bad input: validation happens BEFORE your code runs (exit code 2)")
    result = runner.invoke(app, ["order", "--flavor", "latte", "--shots", "99"], prog_name="coffee")
    print(result.output)
    print(f"   exit code: {result.exit_code}")

    show("4. Interactive: the prompt + confirm read from the piped input")
    result = runner.invoke(app, ["order", "--flavor", "mocha"], input="y\nn\n", prog_name="coffee")
    print(result.output)


if __name__ == "__main__":
    main()
