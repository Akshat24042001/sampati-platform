import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { acknowledge, problemsOptions, REFETCH_MS, zonesOptions } from "./queries";
import { ProblemsList } from "./problems-list";
import { segments } from "./format";
import { ShiftStrip } from "./shift-strip";
import { TrustCard } from "./trust-card";
import type { Incident, ZoneState, ZoneStates } from "./types";
import { useAuth } from "@/stores/auth";

const ZONE_KEY = "z1";
const HTTP_OK = 200;

const incident = (over: Partial<Incident> = {}): Incident =>
  ({
    id: "i1", subject_id: ZONE_KEY, measure: "people_in_zone", compare: "lt", threshold: 1, value: 0,
    status: "open", severity: "high", opened_at: "2026-12-18T10:00:00Z", condition_since: "2026-12-18T09:55:00Z",
    acknowledged_by: null, ...over,
  }) as Incident;

const zone = (over: Partial<ZoneState> = {}): ZoneState => ({
  zone_key: ZONE_KEY, name: "Boiler room", min_people: 1, max_people: null, polygon: [], camera_id: null, state: "empty", reconnecting: false,
  since: "2026-12-18T09:00:00Z", periods: [{ state: "empty", started_at: "2026-12-18T09:00:00Z", ended_at: null }],
  ...over,
});

const states = (zones: ZoneState[]): ZoneStates => ({
  day_start: "2026-12-18T00:00:00Z", now: "2026-12-18T12:00:00Z", zones,
});

const noop = (): void => undefined;
const list = (status: "loading" | "error" | "ready", incidents: Incident[] = []) =>
  renderToStaticMarkup(
    <ProblemsList status={status} incidents={incidents} zones={[zone()]} pendingId={null} failed={false}
      onAcknowledge={noop} onRetry={noop} />,
  );

describe("problems list", () => {
  it("shows loading", () => expect(list("loading")).toContain("Loading open alerts"));
  it("shows error with retry", () => {
    const html = list("error");
    expect(html).toContain("Could not load open alerts");
    expect(html).toContain("Try again");
  });
  it("shows empty with next step", () => {
    const html = list("ready");
    expect(html).toContain("No open alerts");
    expect(html).toContain("This list fills in");
  });
  it("explains an incident and offers Acknowledge", () => {
    const html = list("ready", [incident()]);
    expect(html).toContain("Boiler room");
    expect(html).toContain("Nobody seen. At least 1 should be here.");
    expect(html).toContain("on it");
  });
  it("shows an acknowledged incident without the button", () => {
    const html = list("ready", [incident({ status: "acknowledged", acknowledged_by: "asha" })]);
    expect(html).toContain("asha is on it");
    expect(html).not.toContain(">I&#x27;m on it<");
  });
});

describe("shift strip and trust card", () => {
  it("shows loading, error and empty", () => {
    const strip = (status: "loading" | "error" | "ready", data?: ZoneStates) =>
      renderToStaticMarkup(<ShiftStrip status={status} data={data} onRetry={noop} />);
    expect(strip("loading")).toContain("Loading zones");
    expect(strip("error")).toContain("Could not load the zones");
    expect(strip("ready", states([]))).toContain("No zones yet");
  });
  it("labels Can't see in words with stripes, never Empty", () => {
    const data = states([zone({ state: "unknown", periods: [] })]);
    const html = renderToStaticMarkup(<ShiftStrip status="ready" data={data} onRetry={noop} />);
    expect(html).toContain("Can&#x27;t see");
    expect(html).toContain("repeating-linear-gradient");
    expect(html).not.toContain(">Empty<");
  });
  it("fills gaps with Unknown", () => {
    const parts = segments([{ state: "covered", started_at: "2026-12-18T06:00:00Z", ended_at: null }],
      "2026-12-18T00:00:00Z", "2026-12-18T12:00:00Z");
    expect(parts.map((p) => p.state)).toEqual(["unknown", "covered"]);
    expect(parts[0].widthPercent).toBeCloseTo(50);
  });
  it("counts zones we can see", () => {
    const data = states([zone({ state: "unknown" }), zone({ zone_key: "z2", state: "covered" })]);
    const html = renderToStaticMarkup(<TrustCard data={data} updatedAt={0} />);
    expect(html).toContain("1 of 2");
    expect(html).toContain("not &quot;Empty&quot;");
  });
});

describe("acknowledge", () => {
  const fetchMock = vi.fn<typeof fetch>();
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    useAuth.getState().setSession({ id: "u", username: "a", role: "owner", permissions: [], features: {}, technical: true }, "tok");
  });
  afterEach(() => vi.unstubAllGlobals());

  it("posts with an Idempotency-Key", async () => {
    fetchMock.mockResolvedValueOnce(
      new Response(JSON.stringify({ data: incident({ status: "acknowledged" }), error: null }), { status: HTTP_OK }),
    );
    const result = await acknowledge("i1", "key-1");
    expect(result.status).toBe("acknowledged");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/incidents/i1/acknowledge");
    expect(init?.method).toBe("POST");
    expect((init?.headers as Record<string, string>)["Idempotency-Key"]).toBe("key-1");
  });
});

describe("refresh", () => {
  it("refetches zone states and problems every 10 seconds, even if the live channel is silent", () => {
    expect(REFETCH_MS).toBe(10_000);
    expect(zonesOptions().refetchInterval).toBe(REFETCH_MS);
    expect(problemsOptions().refetchInterval).toBe(REFETCH_MS);
  });
});
