"""Apply the frozen revised route to development, prior challenge and confirmation."""

from .challenge_126 import cases as previous
from .measure_126 import run
from .prose_127 import interpret

if __name__ == "__main__":
    from .confirmation_127 import cases

    run("prose-127", cases(), interpret, previous())
