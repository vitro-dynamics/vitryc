"""Final planned independent transfer panel for this build."""

from .challenge_126 import cases as challenge
from .confirmation_127 import cases as confirmation
from .measure_126 import run
from .prose_128 import interpret

if __name__ == "__main__":
    from .final_128 import cases

    run("prose-128", cases(), interpret, challenge(), confirmation())
