"""Separate process per clip/policy so peak RSS does not leak across methods."""

import argparse

from .benchmark import run_worker


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clip-dir", required=True)
    parser.add_argument("--method", required=True)
    parser.add_argument("--protocol", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    run_worker(args.clip_dir, args.method, args.protocol, args.output_dir)


if __name__ == "__main__":
    main()
