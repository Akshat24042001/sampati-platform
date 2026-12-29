import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi, beforeEach } from "vitest";
import type { Incident, ZoneState } from "@/features/today/types";
import { available, pagesFor } from "./actions";
import { IncidentDetail, Lightbox } from "./incident-detail";
import { IncidentRow, IncidentsScreen } from "./incidents-screen";
import { act, fetchOne, fetchPage } from "./queries";

const address = vi.hoisted(() => ({ search: "" }));
vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: () => undefined }),
  useSearchParams: () => new URLSearchParams(address.search),
}));

// Panels are drawn through a portal into the page. There is no page here, so draw them in place.
vi.mock("react-dom", async (original) => ({ ...(await original<typeof import("react-dom")>()), createPortal: (node: unknown) => node }));
vi.stubGlobal("document", {});

const noop = (): void => undefined;
const incident = (over: Partial<Incident> = {}): Incident =>
  ({
    id: "i1", subject_id: "z1", measure: "people_in_zone", compare: "lt", threshold: 1, value: 0, status: "open",
    severity: "high", opened_at: "2026-12-18T10:00:00Z", condition_since: "2026-12-18T09:55:00Z", mark: null, ...over,
  }) as Incident;
const zones = [{ zone_key: "z1", name: "Boiler room" } as ZoneState];

const detail = (inc: Incident, canAct: boolean, picture: "loading" | "error" | "ready" = "ready", failed = false) =>
  renderToStaticMarkup(
    <IncidentDetail incident={inc} zones={zones} canAct={canAct} picture={{ status: picture, url: "blob:x" }}
      busy={false} failed={failed} onAct={noop} onClose={noop} />,
  );

describe("incident buttons", () => {
  it("shows none without incidents.act", () => {
    expect(available(incident(), false)).toEqual({ acknowledge: false, resolve: false, marks: [] });
    const html = detail(incident(), false);
    expect(html).not.toContain("on it");
    expect(html).not.toContain("Resolve");
    expect(html).not.toContain("False alarm");
  });
  it("offers acknowledge, resolve and marks on an open incident", () => {
    const html = detail(incident(), true);
    for (const word of ["on it", "Resolve", "Real", "False alarm", "Unsure"]) expect(html).toContain(word);
  });
  it("hides acknowledge once acknowledged and everything but marks once resolved", () => {
    expect(available(incident({ status: "acknowledged" }), true).acknowledge).toBe(false);
    const done = available(incident({ status: "resolved" }), true);
    expect(done.resolve).toBe(false);
    expect(done.marks).toHaveLength(3);
  });
});

describe("incident row and detail states", () => {
  it("shows time, zone, sentence and status", () => {
    const html = renderToStaticMarkup(<IncidentRow incident={incident()} zones={zones} onOpen={noop} />);
    expect(html).toContain("Boiler room");
    expect(html).toContain("Nobody seen. At least 1 should be here.");
    expect(html).toContain("Open");
  });
  it("offers False alarm in the list, then says what was marked", () => {
    const row = (over: Partial<Incident>, canAct: boolean) =>
      renderToStaticMarkup(<IncidentRow incident={incident(over)} zones={zones} onOpen={noop} canAct={canAct} onAct={noop} />);
    expect(row({}, true)).toMatch(/<button[^>]*>False alarm/);
    expect(row({ mark: "false_alert" }, true)).toContain("False alarm");
    expect(row({ mark: "false_alert" }, true)).not.toMatch(/<button[^>]*>False alarm/);
    expect(row({}, false)).not.toContain("False alarm");
  });
  it("shows the picture when ready, a short line while loading or when missing", () => {
    expect(detail(incident(), true)).toContain("<img");
    expect(detail(incident(), true, "loading")).toContain("Loading");
    const none = detail(incident(), true, "error");
    expect(none).toContain("No picture");
    expect(none).not.toContain("<img");
  });
  it("shows a failure and the mark", () => {
    const html = detail(incident({ mark: "false_alert" }), true, "ready", true);
    expect(html).toContain("Could not save");
    expect(html).toContain("Marked: False alarm");
  });
  it("shows how often an alert repeated, and nothing when it did not", () => {
    const html = renderToStaticMarkup(<IncidentRow incident={incident({ repeats: 5 })} zones={zones} onOpen={noop} />);
    expect(html).toContain("\u00d75");
    const plain = renderToStaticMarkup(<IncidentRow incident={incident()} zones={zones} onOpen={noop} />);
    expect(plain).not.toContain("\u00d7");
  });
  it("says when an alert was found later in saved video", () => {
    const html = renderToStaticMarkup(<IncidentRow incident={incident({ found_late: true })} zones={zones} onOpen={noop} />);
    expect(html).toContain("Found later");
    const plain = renderToStaticMarkup(<IncidentRow incident={incident()} zones={zones} onOpen={noop} />);
    expect(plain).not.toContain("Found later");
  });
  it("searches on the server", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      new Response(JSON.stringify({ data: { items: [], total: 0, page: 1, page_size: 20 }, error: null }), { status: 200 }),
    );
    await fetchPage("open", 2, " boiler room ");
    expect(String(spy.mock.calls[0]?.[0])).toContain("page=2&page_size=20&q=boiler%20room");
    spy.mockRestore();
  });
  it("counts pages", () => {
    expect(pagesFor(0, 20)).toBe(1);
    expect(pagesFor(41, 20)).toBe(3);
  });
});

describe("alert panel and large picture", () => {
  it("shows the alert in a dialog with the picture ready to enlarge", () => {
    const html = detail(incident(), true);
    expect(html).toContain('role="dialog"');
    expect(html).toContain('aria-label="Make the picture larger"');
    expect(html.match(/role="dialog"/g)).toHaveLength(1);
  });
  it("shows the large picture only while open, with Close", () => {
    const open = renderToStaticMarkup(<Lightbox url="blob:x" open onClose={noop} />);
    expect(open).toContain('role="dialog"');
    expect(open).toContain("Close");
    expect(renderToStaticMarkup(<Lightbox url="blob:x" open={false} onClose={noop} />)).toBe("");
  });
});

describe("opening an alert by link", () => {
  const screen = (id: string, found: Incident | null) => {
    address.search = `id=${id}`;
    const client = new QueryClient();
    client.setQueryData(["incidents", "one", id], found);
    return renderToStaticMarkup(<QueryClientProvider client={client}><IncidentsScreen /></QueryClientProvider>);
  };
  it("opens the alert in the address even when it is not on the page", () => {
    const html = screen("i9", incident({ id: "i9", mark: "real" }));
    expect(html).toContain('role="dialog"');
    expect(html).toContain("Marked: Real");
    expect(html).not.toContain("This alert was not found");
  });
  it("says plainly when there is no such alert", () => {
    expect(screen("gone", null)).toContain("This alert was not found");
  });
  it("fetches by id, and a missing alert is not an error", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      new Response(JSON.stringify({ data: null, error: "Not found" }), { status: 404 }),
    );
    await expect(fetchOne("gone")).resolves.toBeNull();
    expect(String(spy.mock.calls[0]?.[0])).toContain("/incidents/gone");
    spy.mockRestore();
  });
});

describe("changing an incident", () => {
  beforeEach(() => vi.restoreAllMocks());
  it("sends an Idempotency-Key and the mark body", async () => {
    const spy = vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
      new Response(JSON.stringify({ data: incident(), error: null }), { status: 200 }),
    );
    await act("i1", "false_alert", "key-1");
    const [url, init] = spy.mock.calls[0] ?? [];
    expect(String(url)).toContain("/incidents/i1/mark");
    expect(init?.body).toBe(JSON.stringify({ mark: "false_alert" }));
    expect((init?.headers as Record<string, string>)["Idempotency-Key"]).toBe("key-1");
    await act("i1", "resolve", "key-2");
    expect(String(spy.mock.calls[1]?.[0])).toContain("/incidents/i1/resolve");
  });
});
