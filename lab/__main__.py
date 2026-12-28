"""Run archived workbench commands without registering them in the product CLI."""

from vitryc.commands.cli import main
from .studies import commands

if __name__ == "__main__":
    raise SystemExit(main(workbench=commands))
