"""Download/cache the official DAVIS shapes_rotation archive and convert a clip."""

import argparse
from pathlib import Path

from adaptive_event_vo.datasets.davis import SEQUENCES, convert_davis_clip, download_davis


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sequence", choices=SEQUENCES, default="shapes_rotation")
    parser.add_argument("--archive", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--start-s", type=float, default=5)
    parser.add_argument("--duration-s", type=float, default=2)
    args = parser.parse_args()
    args.archive = args.archive or Path(f"data/davis/{args.sequence}.zip")
    args.output_dir = args.output_dir or Path(f"data/davis/{args.sequence}_clip")
    archive = download_davis(args.sequence, args.archive)
    metadata = convert_davis_clip(archive, args.output_dir, start_s=args.start_s, duration_s=args.duration_s, sequence=args.sequence)
    print(f"Prepared {metadata['event_count']:,} real events; manifest: {args.output_dir / 'manifest.json'}")
    print(f"Dataset terms: {metadata['license_url']}; cite {metadata['citation']}")


if __name__ == "__main__":
    main()
