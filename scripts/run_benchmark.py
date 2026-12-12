"""Run the versioned adaptive/VO comparison using the installed package."""

import sys
from adaptive_event_vo.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["benchmark", *sys.argv[1:]]))
