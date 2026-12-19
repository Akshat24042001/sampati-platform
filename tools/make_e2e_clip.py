"""Cut the e2e clip (a person leaves, the room stays empty) from the staged office clip, no re-encoding.

Usage: .venv/Scripts/python -m tools.make_e2e_clip
The source `tests/clips/Office_floor_sub_20261218T101443Z.mp4` is git-ignored; make it with
`python -m tools.record_clip --camera "Office floor" --minutes 10` and stage the scene (D29).
"""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import av

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "tests" / "clips" / "Office_floor_sub_20261218T101443Z.mp4"
TARGET = ROOT / "tests" / "clips" / "e2e_person_leaves.mp4"
START_S = 7 * 60 + 50
END_S = 9 * 60 + 30

logger = logging.getLogger("make_e2e_clip")


def missing_source_message() -> str:
    return (
        f"The staged clip {SOURCE.name} is missing in tests/clips. Record a 10 minute clip where a person "
        "leaves the room with: .venv/Scripts/python -m tools.record_clip "
        '--camera "Office floor" --minutes 10 '
        "and set SOURCE in tools/make_e2e_clip.py to it."
    )


def cut(source: Path = SOURCE, target: Path = TARGET, start_s: float = START_S, end_s: float = END_S) -> int:
    """Copy packets from the first keyframe at or after start_s until end_s. Returns packets written."""
    written = 0
    with av.open(str(source)) as src:
        in_stream = src.streams.video[0]
        tb = in_stream.time_base
        if tb is None:
            raise RuntimeError("clip has no time base")
        start_ts, end_ts = int(start_s / tb), int(end_s / tb)
        with av.open(str(target), mode="w") as dst:
            out_stream = dst.add_stream_from_template(in_stream)
            offset: int | None = None
            for pkt in src.demux(in_stream):
                if pkt.dts is None or pkt.pts is None:
                    continue
                if offset is None:
                    if pkt.pts < start_ts or not pkt.is_keyframe:
                        continue
                    offset = pkt.dts
                if pkt.pts >= end_ts:
                    break
                pkt.pts -= offset
                pkt.dts -= offset
                pkt.stream = out_stream
                dst.mux(pkt)
                written += 1
    return written


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    if not SOURCE.is_file():
        logger.error("%s", missing_source_message())
        return 1
    count = cut()
    logger.info("wrote %s (%d packets)", TARGET.name, count)
    return 0 if count else 1


if __name__ == "__main__":
    sys.exit(main())
