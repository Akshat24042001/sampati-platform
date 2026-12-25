"""The recorder reader against a recorder that speaks RTSP on 127.0.0.1. No real recorder is reached."""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta, timezone
from fractions import Fraction
from itertools import pairwise

import av
import httpx
import numpy as np
import pytest

from vision.catchup.plan import Span
from vision.recorder.depay import Depacketizer, parse_rtp
from vision.recorder.isapi import (
    PAGE,
    RecorderApi,
    RecorderClock,
    channel_in,
    channels_by_address,
    read_clock,
)
from vision.recorder.rtsp import CLOCK, Login, RecorderBusy, RecorderRefused, ReplaySession
from vision.recorder.tests.fake_recorder import FakeRecorder, Shot, rtp
from vision.recorder.video import RecorderConfig, RecorderVideo
from vision.sources.base import SourceError

T0 = datetime(2026, 12, 23, 20, 0, tzinfo=UTC)
FPS, SECONDS, KEY_SECONDS = 10, 12, 4
BEFORE, AFTER = 4, 4  # the recording starts before and goes on after the time asked for
LOGIN = Login("viewer", "p@ss/w:rd")
CAMERA = uuid.uuid4()
INDIA = timezone(timedelta(hours=5, minutes=30))
CHANNELS = """<InputProxyChannelList>
<InputProxyChannel version="1.0"><id>1</id><sourceInputPortDescriptor><ipAddress>192.0.2.7</ipAddress>
</sourceInputPortDescriptor></InputProxyChannel>
<InputProxyChannel version="1.0"><id>3</id><sourceInputPortDescriptor><ipAddress>192.0.2.9</ipAddress>
</sourceInputPortDescriptor></InputProxyChannel></InputProxyChannelList>"""


def shots(codec: str) -> list[Shot]:
    """A real encoded clip: grey that gets brighter, so each picture says when it was taken."""
    encoder = av.CodecContext.create("libx264" if codec == "h264" else "libx265", "w")
    encoder.width, encoder.height, encoder.pix_fmt = 320, 192, "yuv420p"
    encoder.time_base, encoder.framerate = Fraction(1, FPS), Fraction(FPS)
    encoder.gop_size = FPS * KEY_SECONDS
    keys = f"keyint={FPS * KEY_SECONDS}:scenecut=0:bframes=0:log-level=none"
    encoder.options = (
        {"tune": "zerolatency", "x264-params": keys} if codec == "h264" else {"x265-params": keys}
    )
    noise = np.random.default_rng(1).integers(0, 40, (192, 320, 3), dtype=np.uint8)
    out: list[Shot] = []
    packets = []
    for i in range(FPS * (BEFORE + SECONDS + AFTER)):
        picture = av.VideoFrame.from_ndarray(noise + np.uint8(i), format="rgb24")
        picture.pts = i
        packets += encoder.encode(picture)
    packets += encoder.encode(None)
    for packet in packets:
        data = bytes(packet).replace(b"\x00\x00\x00\x01", b"\x00\x00\x01")
        units = [u for u in data.split(b"\x00\x00\x01") if u]
        assert packet.pts is not None
        out.append(Shot(units, T0 + timedelta(seconds=packet.pts / FPS - BEFORE), packet.is_keyframe))
    return out


@pytest.fixture(params=["h264", "hevc"], scope="module")
def clip(request: pytest.FixtureRequest) -> tuple[str, list[Shot]]:
    return request.param, shots(request.param)


def clock_xml(ahead: float = 0) -> str:
    """The office recorder: India time, written here with its offset."""
    shown = (datetime.now(UTC) + timedelta(seconds=ahead)).astimezone(INDIA)
    return f"<Time><localTime>{shown.isoformat()}</localTime><timeZone>CST-5:30:00</timeZone></Time>"


def video(server: FakeRecorder, login: Login = LOGIN, slept: list[float] | None = None) -> RecorderVideo:
    def reply(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/System/time"):
            return httpx.Response(200, text=clock_xml())
        return httpx.Response(200, text=CHANNELS if request.method == "GET" else "<x/>")

    made = RecorderVideo(
        RecorderConfig("127.0.0.1", login, server.port, 3.0),
        {CAMERA: "192.0.2.9"},
        lambda: RecorderApi("127.0.0.1", login, 3.0, httpx.MockTransport(reply)),
        ([] if slept is None else slept).append,
    )
    made.spans(CAMERA, T0, T0 + timedelta(seconds=SECONDS))
    # Exact times are compared, so the milliseconds between two readings of the PC clock must not count.
    made._clock = RecorderClock(timedelta(hours=5, minutes=30), timedelta(0))
    return made


@pytest.fixture
def serve() -> Iterator[list[FakeRecorder]]:
    made: list[FakeRecorder] = []
    yield made
    for server in made:
        server.close()


def test_a_camera_watched_through_the_recorder_is_found_by_its_path(
    clip: tuple[str, list[Shot]], serve: list[FakeRecorder]
) -> None:
    server = FakeRecorder(clip[1], clip[0])
    serve.append(server)
    asked: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.path)
        return httpx.Response(200, text=clock_xml() if request.method == "GET" else "<x/>")

    number = channel_in("/Streaming/Channels/302")
    assert number == 3 and channel_in("/live/main") is None
    made = RecorderVideo(
        RecorderConfig("127.0.0.1", LOGIN, server.port, 3.0),
        {CAMERA: "127.0.0.1"},
        lambda: RecorderApi("127.0.0.1", LOGIN, 3.0, httpx.MockTransport(reply)),
        numbers={CAMERA: number},
    )
    made.spans(CAMERA, T0, T0 + timedelta(seconds=SECONDS))
    made._clock = RecorderClock(timedelta(hours=5, minutes=30), timedelta(0))
    assert not any(path.endswith("/channels") for path in asked)  # an analogue recorder has no such list
    assert times(made, 0, SECONDS, None) == [0.0, 4.0, 8.0]


def times(made: RecorderVideo, first: float, last: float, rate: float | None) -> list[float]:
    span = Span(T0 + timedelta(seconds=first), T0 + timedelta(seconds=last))
    return [round((f.meta.ts - T0).total_seconds(), 2) for f in made.frames(CAMERA, span, rate)]


@pytest.mark.parametrize("send_time", [True, False])
def test_scout_gets_key_frames_only_with_their_real_time(
    clip: tuple[str, list[Shot]], serve: list[FakeRecorder], send_time: bool
) -> None:
    server = FakeRecorder(clip[1], clip[0], send_time=send_time)
    serve.append(server)
    assert times(video(server), 0, SECONDS, None) == [0.0, 4.0, 8.0]
    play = next(h for m, h in server.requests if m == "PLAY")
    assert play["scale"] == "16.000"
    asked = [datetime.strptime(x, CLOCK) for x in play["range"].removeprefix("clock=").split("-")]
    assert abs(asked[0] - T0.replace(tzinfo=None)) <= timedelta(seconds=1.1)  # UTC here, whatever its zone


def test_close_look_gets_the_live_rate(clip: tuple[str, list[Shot]], serve: list[FakeRecorder]) -> None:
    server = FakeRecorder(clip[1], clip[0])
    serve.append(server)
    assert times(video(server), 2, 5, 2.0) == [2.0, 2.5, 3.0, 3.5, 4.0, 4.5]
    assert "frames" not in next(h for m, h in server.requests if m == "PLAY")


def test_the_close_look_uses_the_pictures_already_sent(
    clip: tuple[str, list[Shot]], serve: list[FakeRecorder]
) -> None:
    server = FakeRecorder(clip[1], clip[0])
    serve.append(server)
    made = video(server)
    assert times(made, 0, SECONDS, None) == [0.0, 4.0, 8.0]
    assert times(made, 2, 5, 2.0) == [2.0, 2.5, 3.0, 3.5, 4.0, 4.5]  # starts between two key frames
    assert times(made, 0, SECONDS, 2.0) == times(video(server), 0, SECONDS, 2.0)
    assert len([m for m, _ in server.requests if m == "PLAY"]) == 2  # one each for `made` and the new one
    keys_only = FakeRecorder(clip[1], clip[0], max_scale=None)  # this one sends the scout key frames only
    serve.append(keys_only)
    other = video(keys_only)
    assert times(other, 0, SECONDS, None) == [0.0, 4.0, 8.0]
    assert times(other, 2, 5, 2.0) == [2.0, 2.5, 3.0, 3.5, 4.0, 4.5]


def test_reading_ahead_saves_the_playback_and_never_raises(
    clip: tuple[str, list[Shot]], serve: list[FakeRecorder]
) -> None:
    server = FakeRecorder(clip[1], clip[0])
    serve.append(server)
    made = video(server)
    made.prepare(CAMERA, Span(T0, T0 + timedelta(seconds=SECONDS)))
    assert made.waited == 0  # the work did not wait for it
    assert times(made, 0, SECONDS, None) == [0.0, 4.0, 8.0]
    assert len([m for m, _ in server.requests if m == "PLAY"]) == 1
    always = FakeRecorder(clip[1], clip[0], busy=99)
    serve.append(always)
    late = video(always)
    late.prepare(CAMERA, Span(T0, T0 + timedelta(seconds=SECONDS)))
    with pytest.raises(RecorderBusy):  # it is asked again, and reported, when it is needed
        times(late, 0, SECONDS, None)


def test_a_recorder_without_the_replay_option_still_plays(
    clip: tuple[str, list[Shot]], serve: list[FakeRecorder]
) -> None:
    server = FakeRecorder(clip[1], clip[0], knows_replay=False, max_scale=None)
    serve.append(server)
    assert times(video(server), 0, SECONDS, None) == [0.0, 4.0, 8.0]
    play = [h for m, h in server.requests if m == "PLAY"][-1]
    assert play["rate-control"] == "no" and play["frames"] == "intra/4000"


def test_a_busy_recorder_is_asked_again_slower_and_never_counts_as_no_video(
    clip: tuple[str, list[Shot]], serve: list[FakeRecorder]
) -> None:
    server, slept = FakeRecorder(clip[1], clip[0], busy=3), list[float]()
    serve.append(server)
    assert times(video(server, slept=slept), 0, SECONDS, None) == [0.0, 4.0, 8.0]
    assert [h["scale"] for m, h in server.requests if m == "PLAY"] == ["16.000"] * 3 + ["8.000"]
    assert slept == [0, 1, 3, 1]
    always = FakeRecorder(clip[1], clip[0], busy=99)
    serve.append(always)
    with pytest.raises(RecorderBusy):
        times(video(always), 0, SECONDS, None)


def test_damaged_data_costs_a_few_pictures_and_never_the_rest(
    clip: tuple[str, list[Shot]], serve: list[FakeRecorder]
) -> None:
    server = FakeRecorder(clip[1], clip[0], cut_at=5.0, send_time=False)
    serve.append(server)
    seen = times(video(server), 0, SECONDS, 2.0)
    assert seen[0] == 0 and seen[-1] >= SECONDS - 0.6
    assert max(b - a for a, b in pairwise(seen)) <= KEY_SECONDS + 0.5  # back at the next key frame


def test_a_playback_that_stops_early_goes_on_from_there(
    clip: tuple[str, list[Shot]], serve: list[FakeRecorder]
) -> None:
    server = FakeRecorder(clip[1], clip[0], stop_at=10.0, send_time=False)
    serve.append(server)
    seen = times(video(server), 0, SECONDS, 2.0)
    assert len([m for m, _ in server.requests if m == "PLAY"]) == 2
    assert seen == sorted(set(seen)) and seen[-1] >= SECONDS - 0.6
    assert max(b - a for a, b in pairwise(seen)) <= KEY_SECONDS


def test_a_recorder_that_plays_another_time_is_refused(
    clip: tuple[str, list[Shot]], serve: list[FakeRecorder]
) -> None:
    server = FakeRecorder(clip[1], clip[0], plays_from=T0 - timedelta(hours=5, minutes=30))
    serve.append(server)
    with pytest.raises(RecorderRefused, match="another time"):
        times(video(server), 0, SECONDS, None)


def test_the_recorder_writes_its_local_time_as_if_it_were_utc() -> None:
    now = datetime.now(UTC)
    clock = read_clock(clock_xml(ahead=90), now)
    written = clock.local(T0)
    assert abs(written - (T0 + timedelta(hours=5, minutes=30, seconds=90))) < timedelta(seconds=1)
    assert clock.real(written) == T0
    for unclear in ("<Time/>", "<localTime>2026-12-24T13:22:10</localTime>"):
        with pytest.raises(SourceError, match="time zone"):
            read_clock(unclear, now)


def test_a_refused_login_is_tried_once_and_never_logged(
    clip: tuple[str, list[Shot]], serve: list[FakeRecorder], caplog: pytest.LogCaptureFixture
) -> None:
    server = FakeRecorder(clip[1], clip[0])
    serve.append(server)
    wrong = Login("viewer", "not-the-password")
    with (
        caplog.at_level(logging.DEBUG),
        pytest.raises(SourceError, match="refused the login"),
        ReplaySession("127.0.0.1", server.port, "rtsp://127.0.0.1/x", wrong, 3.0),
    ):
        pass
    assert len(server.requests) == 2  # the question, then one answer with the login
    assert "not-the-password" not in caplog.text and "not-the-password" not in repr(wrong)


def test_a_picture_with_a_lost_packet_is_dropped() -> None:
    build = Depacketizer("h264")
    parts = [(1, 0, False), (2, 0, True), (3, 9, False), (5, 9, True), (6, 18, True)]
    seen = [build.push(p) for n, ts, end in parts if (p := parse_rtp(rtp(n, ts, end, b"\x41ab", None)))]
    assert [u.timestamp for u in seen if u is not None] == [0, 18]
    assert build.lost == 1


def test_channels_are_found_by_camera_address() -> None:
    assert channels_by_address(CHANNELS) == {"192.0.2.7": 1, "192.0.2.9": 3}


def test_search_reads_every_page() -> None:
    minute = "2026-12-23T20:{0:02d}"
    item = f"<timeSpan><startTime>{minute}:00Z</startTime><endTime>{minute}:59Z</endTime>"
    bodies: list[str] = []

    def reply(request: httpx.Request) -> httpx.Response:
        bodies.append(request.content.decode())
        first = 0 if len(bodies) == 1 else PAGE
        return httpx.Response(200, text="".join(item.format(i) for i in range(first, min(first + PAGE, 50))))

    api = RecorderApi("192.0.2.1", LOGIN, 3.0, httpx.MockTransport(reply))
    assert len(api.spans(301, T0, T0 + timedelta(hours=1))) == 50
    assert "<trackID>301</trackID>" in bodies[0] and f"<searchResultPostion>{PAGE}<" in bodies[1]


def test_an_unknown_camera_has_no_video(clip: tuple[str, list[Shot]], serve: list[FakeRecorder]) -> None:
    server = FakeRecorder(clip[1], clip[0])
    serve.append(server)
    assert video(server).spans(uuid.uuid4(), T0, T0 + timedelta(seconds=5)) == []
