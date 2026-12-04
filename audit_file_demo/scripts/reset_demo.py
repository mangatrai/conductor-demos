"""Start fresh: stop running audit runs and empty the demo folders.

    python scripts/reset_demo.py            terminate running runs, clear folders
    python scripts/reset_demo.py --purge    also remove past runs from Orkes
"""
import sys

import _path  # noqa: F401
from app import demo


def main() -> int:
    out = demo.reset(purge="--purge" in sys.argv)
    print(f"  stopped {out['terminated']} running run(s), removed {out['removed']}, "
          f"cleared {out['files']} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
