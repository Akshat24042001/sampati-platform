"""Report the FFmpeg build inside PyAV and opencv-python and give a licence verdict (D6).

PyAV exposes its configure line and licence through `av._core.library_meta`.
opencv-python exposes only versions through `cv2.getBuildInformation()`; its licence string is
read from the bundled FFmpeg DLL/so, and its configure line is reported as unavailable when it
is not in the binary.
"""

from __future__ import annotations

import logging
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger("ffmpeg_licence")

UNKNOWN = "UNKNOWN"
NONFREE_FLAG = "--enable-nonfree"
GPL_FLAG = "--enable-gpl"
# External libraries FFmpeg only allows in GPL builds (x264 and x265 are GPL-2.0-or-later).
GPL_ONLY_FLAGS = frozenset({"--enable-libx264", "--enable-libx265"})
GPL_ONLY_DLL = re.compile(r"libx26[45]", re.IGNORECASE)
_LGPL = re.compile(r"\bLGPL|Lesser General Public|Library General Public", re.IGNORECASE)
_GPL = re.compile(r"\bGPL\b|General Public License", re.IGNORECASE)
_OPENCV_VERSION = re.compile(r"^\s+(avcodec|avformat|avutil|swscale|avdevice):\s+YES\s+\(([^)]+)\)")
_LICENCE_LINE = re.compile(
    rb"lib(?:avcodec|avformat|avutil|swscale|swresample|avdevice|avfilter) license: [ -~]{1,80}"
)


@dataclass
class BuildReport:
    """What one package reports about its FFmpeg build."""

    source: str
    versions: dict[str, str] = field(default_factory=dict)
    configure: str = ""
    licence: str = ""
    bundled_gpl_only: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def verdict(self) -> str:
        return verdict(self.configure, self.licence)


def _licence_says_gpl(licence_text: str) -> bool:
    """True when the licence names GPL and not only LGPL. LGPL phrases are removed first."""
    without_lgpl = _LGPL.sub(" ", licence_text)
    return _GPL.search(without_lgpl) is not None


def verdict(configure: str, license_text: str) -> str:
    """Return NONFREE, GPL, LGPL or UNKNOWN for an FFmpeg build.

    NONFREE wins over everything. GPL when `--enable-gpl`, a GPL-only external library
    (x264, x265) is in the configure line, or the licence says GPL without LGPL.
    LGPL when the licence says LGPL and nothing above applies. Otherwise UNKNOWN.
    """
    flags = set(configure.split())
    if NONFREE_FLAG in flags:
        return "NONFREE"
    if GPL_FLAG in flags or flags & GPL_ONLY_FLAGS or _licence_says_gpl(license_text):
        return "GPL"
    if _LGPL.search(license_text):
        return "LGPL"
    return UNKNOWN


def parse_opencv_versions(build_info: str) -> dict[str, str]:
    """Pull libavcodec, libavformat, libavutil, swscale and avdevice versions from the Video I/O block."""
    versions: dict[str, str] = {}
    in_video_io = False
    for line in build_info.splitlines():
        if line.strip() == "Video I/O:":
            in_video_io = True
            continue
        if not in_video_io:
            continue
        if line and not line.startswith(" "):
            break
        match = _OPENCV_VERSION.match(line)
        if match:
            versions[match.group(1)] = match.group(2)
    return versions


def _pyav_report() -> BuildReport:
    import av._core

    report = BuildReport(source="PyAV (av)")
    configs: set[str] = set()
    licences: set[str] = set()
    for lib_name, meta in sorted(av._core.library_meta.items()):
        version = meta["version"]
        report.versions[lib_name] = f"{version[0]}.{version[1]}.{version[2]}"
        configs.add(meta["configuration"])
        licences.add(meta["license"])
    if len(configs) == 1:
        report.configure = configs.pop()
    if len(licences) == 1:
        report.licence = licences.pop()
    if len(configs) > 1 or len(licences) > 1:
        report.notes.append("libraries report different configure or licence strings")
    package_dir = Path(av.__file__).parent.parent / "av.libs"
    report.bundled_gpl_only = sorted(p.name for p in package_dir.glob("*") if GPL_ONLY_DLL.search(p.name))
    return report


def _opencv_report() -> BuildReport:
    import cv2

    report = BuildReport(source="opencv-python (cv2)")
    report.versions = parse_opencv_versions(cv2.getBuildInformation())
    package_dir = Path(cv2.__file__).parent
    binaries = sorted(package_dir.glob("opencv_videoio_ffmpeg*")) or sorted(package_dir.glob("*ffmpeg*"))
    if not binaries:
        report.notes.append("no bundled FFmpeg binary found in the cv2 folder")
    licences: set[str] = set()
    for binary in binaries:
        for match in _LICENCE_LINE.finditer(binary.read_bytes()):
            licences.add(match.group().decode("ascii"))
    report.licence = "; ".join(sorted(licences))
    report.configure = ""
    report.notes.append("configure line is not present in the wheel, so only the licence string is checked")
    report.bundled_gpl_only = sorted(p.name for p in package_dir.glob("*") if GPL_ONLY_DLL.search(p.name))
    return report


def build_reports() -> list[BuildReport]:
    return [_pyav_report(), _opencv_report()]


def log_report(report: BuildReport) -> None:
    logger.info("%s", report.source)
    for name, version in sorted(report.versions.items()):
        logger.info("  %-14s %s", name, version)
    logger.info("  configure: %s", report.configure or "not available")
    logger.info("  licence: %s", report.licence or "not available")
    if report.bundled_gpl_only:
        logger.info("  GPL-only libraries shipped: %s", ", ".join(report.bundled_gpl_only))
    for note in report.notes:
        logger.info("  note: %s", note)
    logger.info("  verdict: %s", report.verdict)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
    for report in build_reports():
        log_report(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())
