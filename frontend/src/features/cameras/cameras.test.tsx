import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AddressStep } from "./address-step";
import { CameraList, EnableConfirm } from "./camera-list";
import { Stepper } from "./camera-wizard";
import { addressComplete, emptyForm, formOf, testRequest, updateBody, withPaths } from "./form";
import { viewChanged } from "./health";
import { FoundList } from "./find-cameras";
import { PrivacyStep } from "./privacy-step";
import { runTest, switchCamera } from "./queries";
import { reasonText, TestStep } from "./test-step";
import type { AddressForm, Camera, CameraTest, FoundCamera, TestState } from "./types";
import { useAuth } from "@/stores/auth";

const HTTP_OK = 200;
const SECRET = "hunter2-secret";
const noop = (): void => undefined;

const camera = (over: Partial<Camera> = {}): Camera => ({
  id: "c1", name: "Gate", source_kind: "rtsp", enabled: false, host: "10.0.0.5", port: 554,
  main_path: "/main", sub_path: "/sub", username: "viewer", has_password: true, privacy_confirmed_at: null, ...over,
});

const filled = (over: Partial<AddressForm> = {}): AddressForm => ({
  ...emptyForm(), name: "Gate", host: "10.0.0.5", username: "viewer", password: SECRET, ...over,
});

const good: CameraTest = {
  ok: true, reason: null, message: null, codec: "h264", width: 640, height: 360, fps: 12.5, image_base64: "QUJD",
};

const test = (state: TestState) => renderToStaticMarkup(<TestStep state={state} onTest={noop} />);

describe("step 1: address and login", () => {
  it("shows every field and a blank password", () => {
    const html = renderToStaticMarkup(<AddressStep form={emptyForm()} editing={false} onChange={noop} />);
    for (const label of ["Camera name", "Address", "Port", "Sub stream path", "Username", "Password"]) {
      expect(html).toContain(label);
    }
    expect(html).toContain('type="password"');
    expect(html).not.toContain("Leave blank to keep");
  });
  it("says a blank password keeps the saved one when editing", () => {
    const html = renderToStaticMarkup(<AddressStep form={formOf(camera())} editing onChange={noop} />);
    expect(html).toContain("Leave blank to keep the saved password");
    expect(html).toContain('value="10.0.0.5"');
  });
  it("cannot go on without name, address, login and a valid port", () => {
    expect(addressComplete(emptyForm(), false)).toBe(false);
    expect(addressComplete(filled(), false)).toBe(true);
    expect(addressComplete(filled({ password: "" }), false)).toBe(false);
    expect(addressComplete(filled({ password: "" }), true)).toBe(true);
    expect(addressComplete(filled({ port: "70000" }), false)).toBe(false);
  });
  it("sends a password to the test only when one was typed", () => {
    expect(testRequest(filled(), null).password).toBe(SECRET);
    const kept = testRequest(filled({ password: "" }), "c1");
    expect(kept.camera_id).toBe("c1");
    expect(kept.password).toBeNull();
    expect(updateBody(filled({ password: "" })).password).toBeNull();
  });
});

describe("step 2: test", () => {
  it("starts with a Test button and no result", () => {
    const html = test({ kind: "idle" });
    expect(html).toContain("Test connection");
    expect(html).not.toContain("Connected");
  });
  it("disables the button while testing", () => {
    const html = test({ kind: "running" });
    expect(html).toContain("Testing");
    expect(html).toContain("disabled");
  });
  it("shows the picture, facts and that nothing is saved", () => {
    const html = test({ kind: "ok", result: good });
    expect(html).toContain("Connected");
    expect(html).toContain("data:image/jpeg;base64,QUJD");
    expect(html).toContain("H264");
    expect(html).toContain("640 by 360");
    expect(html).toContain("12.5");
    expect(html).toContain("It is not saved");
    expect(html).toContain("Test again");
  });
  it.each([
    ["unreachable", "Cannot reach the camera at that address"],
    ["wrong_login", "refused the username or password"],
    ["wrong_path", "not on that stream path"],
    ["timed_out", "did not answer in time"],
    ["codec_unsupported", "video format Sampati cannot read"],
    ["network", "Could not reach the Sampati server"],
    ["other_network", "not on the same network"],
    ["something_new", "The test did not work. Check the details"],
  ])("explains %s in plain words", (reason, words) => {
    const html = test({ kind: "failed", reason });
    expect(html).toContain('role="alert"');
    expect(html).toContain(words);
    expect(reasonText(reason)).toContain(words);
    expect(html).not.toContain("data:image");
  });
});

describe("finding cameras", () => {
  const list = (found: FoundCamera[]) =>
    renderToStaticMarkup(<FoundList found={found} chosen="10.0.0.5" onPick={noop} />);
  it("lists what answered, marks the chosen one and those already added", () => {
    const html = list([
      { host: "10.0.0.5", name: "Gate model", added: false },
      { host: "10.0.0.6", name: null, added: true },
    ]);
    expect(html).toContain("2 found");
    expect(html).toContain("Gate model");
    expect(html).toContain("Camera or recorder");
    expect(html).toContain("Already added");
    expect(html.match(/aria-pressed="true"/g)).toHaveLength(1);
  });
  it("says what to check when nothing answers", () => {
    expect(list([])).toContain("same network as the cameras");
  });
  it("fills in the stream paths found, but keeps typed ones", () => {
    const found = { ...good, sub_path: "/s", main_path: "/m" };
    expect(withPaths(filled(), found)).toMatchObject({ subPath: "/s", mainPath: "/m" });
    expect(withPaths(filled({ subPath: "/mine" }), found).subPath).toBe("/mine");
  });
  it("shows the server's own sentence when it refuses the address", () => {
    expect(test({ kind: "failed", reason: "network", message: "That address does not look right." })).toContain("does not look right");
  });
});

describe("step 3: privacy and save", () => {
  it("shows an unticked box that must be ticked", () => {
    const html = renderToStaticMarkup(<PrivacyStep checked={false} failed={false} onChange={noop} />);
    expect(html).toContain("toilets, changing rooms or rest areas");
    expect(html).toContain('type="checkbox"');
    expect(html).not.toContain("checked");
  });
  it("shows the ticked box and a save error", () => {
    const html = renderToStaticMarkup(<PrivacyStep checked failed onChange={noop} />);
    expect(html).toContain("checked");
    expect(html).toContain("Could not save the camera");
  });
  it("marks the current step", () => {
    const html = renderToStaticMarkup(<Stepper current="test" />);
    expect(html).toContain('aria-current="step"');
    expect(html).toContain("2. Test");
  });
});

describe("camera list", () => {
  const list = (status: "loading" | "error" | "ready", cameras: Camera[] = [], canEdit = true, confirmingId: string | null = null) =>
    renderToStaticMarkup(
      <CameraList status={status} cameras={cameras} canEdit={canEdit} confirmingId={confirmingId} failed={false}
        onAdd={noop} onEdit={noop} onSwitchOff={noop} onAskOn={noop} onConfirmOn={noop} onCancelOn={noop} onRetry={noop} />,
    );
  it("offers Delete on each row to people who may edit", () => {
    const cam = { id: "c9", name: "Demo camera", source_kind: "file", enabled: false, has_password: false } as Camera;
    expect(list("ready", [cam])).toContain("Delete Demo camera");
    expect(list("ready", [cam], false)).not.toContain("Delete Demo camera");
  });

  it("shows loading, error with retry and empty with next step", () => {
    expect(list("loading")).toContain("Loading cameras");
    const err = list("error");
    expect(err).toContain("Could not load the cameras");
    expect(err).toContain("Try again");
    const empty = list("ready");
    expect(empty).toContain("No cameras yet");
    expect(empty).toContain("Add a camera");
  });
  it("lists cameras with edit button and a switch each, and never a password", () => {
    const html = list("ready", [camera(), camera({ id: "c2", name: "Dock", enabled: true })]);
    expect(html).toContain("Gate");
    expect(html).toContain('role="switch"');
    expect(html).toContain('aria-label="Camera Gate on"');
    expect(html).toContain('aria-checked="false"');
    expect(html).toContain('aria-checked="true"');
    expect(html).toContain("No zone yet");
    expect(html).toContain("Edit");
    expect(html).not.toContain(SECRET);
  });
  it("hides add and edit from people who cannot edit", () => {
    const html = list("ready", [camera()], false);
    expect(html).not.toContain("Add a camera");
    expect(html).not.toContain("Edit");
    expect(html).not.toContain('role="switch"');
  });
  it("offers the new normal view only on a camera whose view changed", () => {
    const html = (onNormalView?: () => void) => renderToStaticMarkup(
      <CameraList status="ready" cameras={[camera(), camera({ id: "c2", name: "Dock" })]} changedIds={["c2"]} onNormalView={onNormalView} canEdit={false} confirmingId={null} failed={false}
        onAdd={noop} onEdit={noop} onSwitchOff={noop} onAskOn={noop} onConfirmOn={noop} onCancelOn={noop} onRetry={noop} />,
    );
    expect(html(noop).match(/This is the new normal view/g)).toHaveLength(1);
    expect(html()).not.toContain("This is the new normal view");
    const status = (reason: string | null) => ({ camera_id: "c2", name: "Dock", status: "cannot_see" as const, reason, since: null, drops: 0 });
    expect(["blocked", "moved", "no_frames", null].map((r) => viewChanged(status(r)))).toEqual([true, true, false, false]);
  });
  it("asks for the privacy tick before switching on", () => {
    // The confirm opens in a side panel, so the table itself stays as it was.
    expect(list("ready", [camera()], true, "c1")).toContain('aria-label="Camera Gate on"');
    const html = renderToStaticMarkup(<EnableConfirm onConfirm={noop} onCancel={noop} />);
    expect(html).toContain("toilets, changing rooms or rest areas");
    expect(html).toContain("disabled");
  });
});

describe("calls", () => {
  const fetchMock = vi.fn<typeof fetch>();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    useAuth.getState().setSession({ id: "u", username: "a", role: "admin", permissions: [], features: {}, technical: true }, "tok");
  });
  afterEach(() => vi.unstubAllGlobals());
  const reply = (data: unknown) => new Response(JSON.stringify({ data, error: null }), { status: HTTP_OK });

  it("test posts once to /cameras/test", async () => {
    fetchMock.mockResolvedValueOnce(reply(good));
    const result = await runTest(testRequest(filled(), null));
    expect(result.ok).toBe(true);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/cameras/test");
  });
  it("switching on sends the privacy tick, switching off does not", async () => {
    fetchMock.mockImplementation(() => Promise.resolve(reply(camera({ enabled: true }))));
    await switchCamera("c1", true, true);
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/cameras/c1/enable");
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({ privacy_confirmed: true });
    await switchCamera("c1", false, false);
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/cameras/c1/disable");
    expect(fetchMock.mock.calls[1][1]?.body).toBeUndefined();
  });
});
