"""Prepare only the intervals declared in a versioned research protocol."""

import argparse
from pathlib import Path

from adaptive_event_vo.datasets.davis import convert_davis_clip, download_davis
from adaptive_event_vo.evaluation.benchmark import load_protocol


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", default="configs/research_protocol.json")
    parser.add_argument("--archive-dir", type=Path, default=Path("data/davis"))
    parser.add_argument("--output-dir", type=Path, default=Path("data/research"))
    args = parser.parse_args()
    p = load_protocol(args.protocol)
    for clip in p["development"] + p["test"]:
        archive = download_davis(clip["sequence"], args.archive_dir / (clip["sequence"] + ".zip"))
        metadata = convert_davis_clip(archive, args.output_dir / clip["id"], start_s=clip["start_s"], duration_s=clip["duration_s"], sequence=clip["sequence"])
        print(f"{clip['id']}: {metadata['event_count']:,} events", flush=True)


if __name__ == "__main__":
    main()
