"""One connection attempt to a camera's sub stream: codec, size, frame rate and one test picture (P3-01).

The picture is returned to the caller and never stored. Failures become plain reasons. No address with a
login, and no password, ever goes into a log line or an error message here.
"""

from __future__ import annotations

import fractions
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from urllib.parse import quote

import av
import av.error

logger = logging.getLogger(__name__)

MICROSECONDS = 1_000_000
SUPPORTED_CODECS = frozenset({"h264", "hevc"})
JPEG_PIXEL_FORMAT = "yuvj420p"
JPEG_TIME_BASE = fractions.Fraction(1, 25)


class FailReason(StrEnum):
    UNREACHABLE = "unreachable"
    WRONG_LOGIN = "wrong_login"
    WRONG_PATH = "wrong_path"
    TIMED_OUT = "timed_out"
    CODEC_UNSUPPORTED = "codec_unsupported"
    OTHER_NETWORK = "other_network"


MESSAGES: dict[FailReason, str] = {
    FailReason.UNREACHABLE: "Cannot reach the camera at that address. Check the address and port.",
    FailReason.WRONG_LOGIN: "The camera refused the username or password.",
    FailReason.WRONG_PATH: "The camera answered, but not on that stream path. Check the sub stream path.",
    FailReason.TIMED_OUT: "The camera did not answer in time.",
    FailReason.CODEC_UNSUPPORTED: "The camera sends a video format Sampati cannot read. Use H.264 or H.265.",
    FailReason.OTHER_NETWORK: "This computer is not on the same network as that camera. "
    "Connect it to the camera network, or check the address.",
}


class ProbeError(Exception):
    """A failed test. `reason` is one of the plain reasons; the message is safe to show."""

    def __init__(self, reason: FailReason) -> None:
        super().__init__(MESSAGES[reason])
        self.reason = reason


@dataclass(frozen=True)
class ProbeTarget:
    host: str
    port: int
    path: str
    username: str
    password: str = field(repr=False)

    def url(self) -> str:
        """The address with the login. Only handed to the probe, never logged."""
        login = f"{quote(self.username, safe='')}:{quote(self.password, safe='')}"
        path = self.path if self.path.startswith("/") or not self.path else f"/{self.path}"
        return f"rtsp://{login}@{self.host}:{self.port}{path}"


@dataclass(frozen=True)
class ProbeResult:
    codec: str
    width: int
    height: int
    fps: float | None
    jpeg: bytes = field(repr=False)


Probe = Callable[[ProbeTarget, float], ProbeResult]


def classify(exc: BaseException) -> FailReason:
    """Map an FFmpeg or socket error to a plain reason, by type only (messages can hold the address)."""
    if isinstance(
        exc, av.error.HTTPUnauthorizedError | av.error.HTTPForbiddenError | av.error.PermissionError
    ):
        return FailReason.WRONG_LOGIN
    # It answered, but has no video there. Makes differ: 404, 400 (Prama), a closed line, an empty stream.
    if isinstance(exc, av.error.HTTPClientError | av.error.HTTPServerError | av.error.EOFError | IndexError):
        return FailReason.WRONG_PATH
    if isinstance(exc, av.error.TimeoutError | av.error.ContainerTimeoutError | TimeoutError):
        return FailReason.TIMED_OUT
    if isinstance(exc, av.error.DecoderNotFoundError | av.error.DemuxerNotFoundError):
        return FailReason.CODEC_UNSUPPORTED
    return FailReason.UNREACHABLE


def _encode_jpeg(frame: av.VideoFrame) -> bytes:
    ctx = av.CodecContext.create("mjpeg", "w")
    ctx.width, ctx.height = frame.width, frame.height
    ctx.pix_fmt = JPEG_PIXEL_FORMAT
    ctx.time_base = JPEG_TIME_BASE
    packets = ctx.encode(frame.reformat(format=JPEG_PIXEL_FORMAT)) + ctx.encode(None)
    return b"".join(bytes(p) for p in packets)


def _read(target: ProbeTarget, timeout_s: float) -> ProbeResult:
    options = {"rtsp_transport": "tcp", "timeout": str(int(timeout_s * MICROSECONDS))}
    container = av.open(target.url(), mode="r", options=options, timeout=timeout_s)
    try:
        stream = container.streams.video[0]
        codec = stream.codec_context.name
        if codec not in SUPPORTED_CODECS:
            raise ProbeError(FailReason.CODEC_UNSUPPORTED)
        rate = stream.average_rate or stream.guessed_rate
        for frame in container.decode(stream):
            return ProbeResult(
                codec=codec,
                width=frame.width,
                height=frame.height,
                fps=float(rate) if rate else None,
                jpeg=_encode_jpeg(frame),
            )
        raise ProbeError(FailReason.TIMED_OUT)
    finally:
        container.close()


def pyav_probe(target: ProbeTarget, timeout_s: float) -> ProbeResult:
    """Open the stream once, read one picture, close. Raises ProbeError only."""
    try:
        return _read(target, timeout_s)
    except ProbeError:
        raise
    except Exception as exc:
        reason = classify(exc)
        logger.warning("camera test failed: %s (%s)", reason.value, type(exc).__name__)
        raise ProbeError(reason) from None
