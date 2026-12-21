"""Archive 17 WAT cases and generate storage, operations and Salem reports."""

import argparse
from pathlib import Path

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("watershed", type=Path)
    args = parser.parse_args()
    from archive_wat_analysis import process
    process(args.watershed)
