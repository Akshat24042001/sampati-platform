import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { endedPermits, openPermits, openProblem, timeLeft, usedPercent, validUntil, zonesWithPermit, type Permit } from "./logic";
import { OpenPermitForm } from "./open-form";
import { PermitCard } from "./permits-screen";

// Panels are drawn through a portal into the page. There is no page here, so draw them in place.
vi.mock("react-dom", async (original) => ({ ...(await original<typeof import("react-dom")>()), createPortal: (node: unknown) => node }));

const NOW = new Date("2026-12-22T10:00:00Z");
const make = (over: Partial<Permit> = {}): Permit => ({
  id: "p1", zone_key: "z1", zone_name: "Tank 2", work: "Welding on tank 2", issued_by: "akshat",
  opened_at: "2026-12-22T08:00:00Z", valid_until: "2026-12-22T12:30:00Z",
  closed_at: null, closed_by: null, close_note: null, status: "open", ...over,
});
const noop = (): void => undefined;

describe("permit times", () => {
  it("ends after the quick hours, or at the next time the clock shows", () => {
    expect(validUntil(4, "", NOW)?.toISOString()).toBe("2026-12-22T14:00:00.000Z");
    const local = new Date(2026, 11, 22, 17, 0);
    expect(validUntil("custom", "18:30", local)?.getHours()).toBe(18);
    expect(validUntil("custom", "18:30", local)?.getDate()).toBe(22);
    expect(validUntil("custom", "06:00", local)?.getDate()).toBe(23);
    expect(validUntil("custom", "", local)).toBeNull();
  });
  it("says how long is left and how much time has gone", () => {
    expect(timeLeft(make(), NOW)).toBe("2 h 30 min left");
    expect(timeLeft(make({ valid_until: "2026-12-22T10:40:00Z" }), NOW)).toBe("40 min left");
    expect(timeLeft(make({ valid_until: "2026-12-22T12:00:00Z" }), NOW)).toBe("2 h left");
    expect(timeLeft(make({ valid_until: "2026-12-22T09:00:00Z" }), NOW)).toBe("Ending now");
    expect(usedPercent(make({ valid_until: "2026-12-22T12:00:00Z" }), NOW)).toBe(50);
  });
});

describe("permit lists", () => {
  it("splits open and ended, and knows which zones have a permit", () => {
    const all = [make(), make({ id: "p2", zone_key: "z2", status: "expired" }), make({ id: "p3", status: "closed" })];
    expect(openPermits(all).map((p) => p.id)).toEqual(["p1"]);
    expect(endedPermits(all).map((p) => p.id)).toEqual(["p2", "p3"]);
    expect([...zonesWithPermit(all)]).toEqual(["z1"]);
  });
  it("asks for a zone, the work and an end time", () => {
    expect(openProblem("", "x", NOW)).toBe("permits.needZone");
    expect(openProblem("z1", "  ", NOW)).toBe("permits.needWork");
    expect(openProblem("z1", "Welding", null)).toBe("permits.needTime");
    expect(openProblem("z1", "Welding", NOW)).toBeNull();
  });
  it("shows a card with zone, work, who opened it and Close only for managers", () => {
    const html = renderToStaticMarkup(<PermitCard permit={make()} canManage onClose={noop} now={NOW} />);
    for (const text of ["Tank 2", "Welding on tank 2", "Opened by akshat", "Close permit", "2 h 30 min left"]) expect(html).toContain(text);
    expect(renderToStaticMarkup(<PermitCard permit={make()} canManage={false} onClose={noop} />)).not.toContain("Close permit");
  });
});

describe("open permit panel", () => {
  it("shows the form in a dialog with zone, work and Open", () => {
    vi.stubGlobal("document", {});
    const html = renderToStaticMarkup(
      <QueryClientProvider client={new QueryClient()}>
        <OpenPermitForm zones={[{ id: "z1", name: "Tank 2" }]} onDone={noop} />
      </QueryClientProvider>,
    );
    vi.unstubAllGlobals();
    expect(html).toContain('role="dialog"');
    for (const text of ["Tank 2", "<form", "Open permit"]) expect(html).toContain(text);
  });
});
