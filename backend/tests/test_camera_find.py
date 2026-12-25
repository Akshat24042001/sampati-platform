"""Adding a camera on an unknown network: search, stream path, pasted addresses, plain reasons (D54)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from backend.app.modules.access.permissions import ADMIN, VIEWER
from backend.app.modules.cameras import find, restream, wizard
from backend.app.modules.cameras.address import clean_host, clean_path, on_other_network, unpack
from backend.app.modules.cameras.find import FoundDevice, name_in
from backend.app.modules.cameras.paths import find_paths, onvif_paths
from backend.app.modules.cameras.probe import FailReason, ProbeError, ProbeResult, ProbeTarget
from backend.tests.appclient import Env, run
from backend.tests.test_camera_routes import HOST, PASSWORD, URL, USER, FakeProbe, _body, _name, _token
from contracts.secret_store import load_key

TARGET = ProbeTarget(host="10.0.0.9", port=554, path="", username=USER, password=PASSWORD)
PICTURE = ProbeResult(codec="h264", width=640, height=360, fps=None, jpeg=b"x")


@pytest.fixture(autouse=True)
def key_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    load_key(tmp_path / "test.key")
    monkeypatch.setenv("SAMPATI_KEY_FILE", str(tmp_path / "test.key"))
    yield


def _camera(*good: str, other: FailReason = FailReason.WRONG_PATH) -> tuple[Any, list[str]]:
    asked: list[str] = []

    def probe(target: ProbeTarget, _timeout: float) -> ProbeResult:
        asked.append(target.path)
        if target.path in good:
            return PICTURE
        raise ProbeError(other)

    return probe, asked


def _told(*paths: str) -> Callable[[ProbeTarget, float], list[str]]:
    return lambda _target, _timeout: list(paths)


def test_a_known_make_is_found_and_both_paths_returned() -> None:
    probe, _ = _camera("/stream2", "/stream1")
    paths, _ = find_paths(TARGET, 1, probe, _told())
    assert (paths.sub, paths.main) == ("/stream2", "/stream1")


def test_a_camera_with_one_stream_uses_it_for_both() -> None:
    probe, _ = _camera("/Streaming/Channels/101")
    paths, _ = find_paths(TARGET, 1, probe, _told())
    assert paths.sub == paths.main == "/Streaming/Channels/101"


def test_an_unknown_make_is_asked_and_its_light_stream_is_used() -> None:
    probe, _ = _camera("/sharp", "/light")
    paths, _ = find_paths(TARGET, 1, probe, _told("/sharp", "/light"))
    assert (paths.sub, paths.main) == ("/light", "/sharp")


def test_a_wrong_login_is_tried_once_only_so_the_camera_is_not_locked() -> None:
    probe, asked = _camera(other=FailReason.WRONG_LOGIN)
    with pytest.raises(ProbeError) as caught:
        find_paths(TARGET, 1, probe, _told("/x"))
    assert caught.value.reason is FailReason.WRONG_LOGIN and len(asked) == 1


def test_a_silent_camera_is_not_waited_for_on_every_path() -> None:
    probe, asked = _camera(other=FailReason.TIMED_OUT)
    with pytest.raises(ProbeError) as caught:
        find_paths(TARGET, 1, probe, _told())
    assert caught.value.reason is FailReason.TIMED_OUT and len(asked) == 1


def _onvif(request: httpx.Request) -> httpx.Response:
    body = request.content.decode()
    assert PASSWORD not in body  # only its digest is sent
    if "GetSystemDateAndTime" in body:
        when = "<t:Time><t:Hour>1</t:Hour><t:Minute>2</t:Minute><t:Second>3</t:Second></t:Time>"
        when += "<t:Date><t:Year>1970</t:Year><t:Month>1</t:Month><t:Day>4</t:Day></t:Date>"
        return httpx.Response(200, text=f"<t:UTCDateTime>{when}</t:UTCDateTime>")
    if "GetCapabilities" in body:
        return httpx.Response(200, text="<t:Media><t:XAddr>http://1.1.1.1/onvif/m2</t:XAddr></t:Media>")
    assert request.url.path == "/onvif/m2" and request.url.host == TARGET.host
    assert "1970-01-04T01:02:03Z" in body  # stamped with the camera's own clock
    if "GetProfiles" in body:
        return httpx.Response(200, text='<m:Profiles fixed="true" token="a"/><m:Profiles token="b"/>')
    which = "a" if ">a</m:ProfileToken>" in body else "b"
    return httpx.Response(200, text=f"<t:Uri>rtsp://1.1.1.1:554/live?s={which}&amp;p=1</t:Uri>")


def test_the_camera_tells_its_own_paths_over_onvif() -> None:
    assert onvif_paths(TARGET, 1, httpx.MockTransport(_onvif)) == ["/live?s=a&p=1", "/live?s=b&p=1"]


@pytest.mark.parametrize("text", ["", "<not onvif", "<t:Uri>http://evil/x</t:Uri>"])
def test_a_device_that_does_not_speak_onvif_gives_nothing(text: str) -> None:
    transport = httpx.MockTransport(lambda _r: httpx.Response(200, text=text))
    assert onvif_paths(TARGET, 1, transport) == []


def test_addresses_people_type() -> None:
    assert clean_host(" 192.168.1.5 ") == "192.168.1.5"
    assert clean_host("gate-cam.local") == "gate-cam.local"
    for wrong in ("192.168.1", "192.168.1.500", "a b", "x@y"):
        with pytest.raises(ValueError, match="does not look right"):
            clean_host(wrong)
    assert clean_path("live/1") == "/live/1" and clean_path(" ") == ""


def test_a_pasted_address_fills_the_other_fields_but_typed_ones_win() -> None:
    pasted = unpack({"host": "rtsp://bob:p%40ss@10.0.0.2:8554/live?x=1", "port": 554, "sub_path": ""})
    assert pasted == {
        "host": "10.0.0.2", "port": 8554, "sub_path": "/live?x=1", "username": "bob", "password": "p@ss"
    }  # fmt: skip
    assert unpack({"host": "http://10.0.0.2/doc/login"}) == {"host": "10.0.0.2"}
    assert unpack({"host": "10.0.0.2:8554", "username": "al"}) == {
        "host": "10.0.0.2", "port": 8554, "username": "al"
    }  # fmt: skip


def test_other_network_only_for_private_addresses_off_every_own_network() -> None:
    assert on_other_network("192.168.1.5", ["192.168.0.7"]) is True
    assert on_other_network("192.168.1.5", ["10.0.0.1", "192.168.1.9"]) is False
    assert on_other_network("8.8.8.8", ["192.168.0.7"]) is False
    assert on_other_network("gate.local", ["192.168.0.7"]) is False


def test_the_name_a_device_gives_itself() -> None:
    assert name_in("onvif://www.onvif.org/name/Gate%20cam onvif://www.onvif.org/hardware/X1") == "Gate cam"
    assert name_in("onvif://www.onvif.org/hardware/X1") == "X1" and name_in("nothing") is None


def test_search_joins_both_ways(monkeypatch: pytest.MonkeyPatch) -> None:
    async def ports(_own: list[str]) -> list[str]:
        return ["10.0.0.20", "10.0.0.3"]

    monkeypatch.setattr(find, "own_addresses", lambda: ["10.0.0.1"])
    monkeypatch.setattr(find, "_ask", lambda _own, _seconds: {"10.0.0.3": "Gate", "10.0.0.4": None})
    monkeypatch.setattr(find, "_open_ports", ports)
    assert asyncio.run(find.find_devices()) == [
        FoundDevice("10.0.0.3", "Gate"),
        FoundDevice("10.0.0.4", None),
        FoundDevice("10.0.0.20", None),
    ]


def test_find_and_test_routes(migrated_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    async def found() -> list[FoundDevice]:
        return [FoundDevice(HOST, "Gate"), FoundDevice("10.9.8.8", None)]

    monkeypatch.setattr(wizard, "find_fn", found)
    monkeypatch.setattr(wizard, "probe_fn", FakeProbe())

    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        await env.client.post(URL, json=_body(_name()), headers=admin)
        reply = await env.client.post(f"{URL}/find", headers=admin)
        assert {d["host"]: d["added"] for d in reply.json()["data"]} == {HOST: True, "10.9.8.8": False}
        assert (await env.client.post(f"{URL}/find", headers=await _token(env, VIEWER))).status_code == 403
        tested = await env.client.post(f"{URL}/test", json=_body("x", sub_path=""), headers=admin)
        data = tested.json()["data"]
        assert data["sub_path"] == "/Streaming/Channels/102" and data["main_path"].endswith("101")
        wrong = await env.client.post(f"{URL}/test", json=_body("x", host="192.168.1"), headers=admin)
        assert wrong.status_code == 422 and wrong.json()["error"].startswith(
            "That address does not look right"
        )

    run(migrated_db, scenario)


def test_off_network_camera_says_so(migrated_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(wizard, "probe_fn", FakeProbe(fail=FailReason.TIMED_OUT))
    monkeypatch.setattr(wizard, "own_addresses", lambda: ["192.168.0.7"])

    async def scenario(env: Env) -> None:
        r = await env.client.post(f"{URL}/test", json=_body("x"), headers=await _token(env, ADMIN))
        assert r.json()["data"]["reason"] == "other_network"

    run(migrated_db, scenario)


def test_an_edit_reaches_live_video_at_once(migrated_db: str, monkeypatch: pytest.MonkeyPatch) -> None:
    sent: list[str | None] = []

    async def sync(camera: Any) -> bool:
        sent.append(camera.host)
        return True

    monkeypatch.setattr(restream, "sync", sync)

    async def scenario(env: Env) -> None:
        admin = await _token(env, ADMIN)
        cid = (await env.client.post(URL, json=_body(_name()), headers=admin)).json()["data"]["id"]
        await env.client.patch(f"{URL}/{cid}", json={"host": "10.9.8.50"}, headers=admin)
        assert sent == [HOST, "10.9.8.50"]

    run(migrated_db, scenario)
