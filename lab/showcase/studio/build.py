"""Build standalone Studio with synthetic, Core-computed examples. No real project access."""

from argparse import ArgumentParser
from pathlib import Path

from showcase.build import compile_page
from src.studio.api.samples import examples


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    page = compile_page(Path(__file__).parent, examples())
    with args.output.open("x", encoding="utf-8") as f:
        f.write(page)
