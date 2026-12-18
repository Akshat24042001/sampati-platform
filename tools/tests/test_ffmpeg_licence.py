"""Tests for the FFmpeg licence verdict and the OpenCV version parser (D6)."""

from __future__ import annotations

import pytest

from tools.ffmpeg_licence import parse_opencv_versions, verdict

PYAV_CONFIGURE = (
    "--disable-static --enable-shared --enable-version3 --enable-libx264 "
    "--enable-libx265 --enable-libdav1d --disable-encoder='avui,dca'"
)
LGPL_CONFIGURE = "--disable-static --enable-shared --enable-version3 --enable-libdav1d --enable-zlib"
LGPL3 = "LGPL version 3 or later"
LGPL21 = "LGPL version 2.1 or later"
GPL2 = "GPL version 2 or later"
OPENCV_INFO = """
General configuration for OpenCV 5.1.0 =====================================
  Video I/O:
    FFMPEG:                      YES (prebuilt binaries)
      avcodec:                   YES (63.1.102)
      avformat:                  YES (63.1.102)
      avutil:                    YES (61.1.102)
      swscale:                   YES (10.1.102)
      avdevice:                  NO
    GStreamer:                   NO

  Parallel framework:            Concurrency
"""


@pytest.mark.parametrize(
    ("configure", "licence", "expected"),
    [
        (LGPL_CONFIGURE, LGPL3, "LGPL"),
        ("", LGPL21, "LGPL"),
        ("--enable-gpl --enable-version3", "GPL version 3 or later", "GPL"),
        ("--enable-gpl", LGPL3, "GPL"),
        (PYAV_CONFIGURE, LGPL3, "GPL"),
        ("--enable-libx265", "", "GPL"),
        ("", GPL2, "GPL"),
        ("--enable-nonfree --enable-gpl", GPL2, "NONFREE"),
        ("--enable-nonfree --enable-version3", LGPL3, "NONFREE"),
        ("", "GNU Lesser General Public License version 2.1", "LGPL"),
        ("", "", "UNKNOWN"),
        ("--disable-static --enable-shared", "", "UNKNOWN"),
    ],
)
def test_verdict_table(configure: str, licence: str, expected: str) -> None:
    assert verdict(configure, licence) == expected


def test_verdict_flag_match_is_whole_token() -> None:
    # "--enable-libx2645" must not count as libx264 or libx265.
    assert verdict("--enable-libx2645", LGPL3) == "LGPL"


def test_parse_opencv_versions_reads_video_io_block_only() -> None:
    versions = parse_opencv_versions(OPENCV_INFO)
    assert versions == {
        "avcodec": "63.1.102",
        "avformat": "63.1.102",
        "avutil": "61.1.102",
        "swscale": "10.1.102",
    }


def test_parse_opencv_versions_ignores_missing_block() -> None:
    assert parse_opencv_versions("Platform:\n    avcodec: YES (1.2.3)\n") == {}
