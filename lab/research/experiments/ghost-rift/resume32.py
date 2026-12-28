"""Re-enter run.run in a fresh output directory for just the unstarted size."""
import run
from builtins import range as original
def keep32(*args):
    if args==(768,):
        return original(3,768,4)
    return original(*args)
run.range=keep32
run.run()
