import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { AddPersonForm } from "./add-form";
import { EditPersonForm } from "./edit-form";
import { addProblem, locksFor, rolesFor, type Me, type Person } from "./logic";
import { PeopleTable } from "./users-screen";

// Panels are drawn through a portal into the page. There is no page here, so draw them in place.
vi.mock("react-dom", async (original) => ({ ...(await original<typeof import("react-dom")>()), createPortal: (node: unknown) => node }));

const make = (over: Partial<Person> = {}): Person => ({
  id: "o1", username: "asha", role: "Owner", is_active: true, last_login_at: null, ...over,
});
const owner: Me = { id: "o1", role: "Owner" };
const admin: Me = { id: "a1", role: "Admin" };
const noop = (): void => undefined;

function draw(node: ReactNode): string {
  vi.stubGlobal("document", {});
  const html = renderToStaticMarkup(<QueryClientProvider client={new QueryClient()}>{node}</QueryClientProvider>);
  vi.unstubAllGlobals();
  return html;
}

describe("who can change whom", () => {
  const viewer = make({ id: "v1", username: "ravi", role: "Viewer" });
  const second = make({ id: "o2", username: "meena" });

  it("never lets the last Owner go", () => {
    const locks = locksFor(make(), owner, [make(), viewer, make({ id: "o3", is_active: false })]);
    expect(locks.role).toBe("users.lastOwner");
    expect(locks.off).toBe("users.lastOwner");
  });
  it("never lets people change their own role or switch themself off", () => {
    const locks = locksFor(make(), owner, [make(), second]);
    expect([locks.all, locks.role, locks.off]).toEqual([null, "users.selfRole", "users.selfOff"]);
    expect(locksFor(viewer, owner, [make(), viewer])).toEqual({ all: null, role: null, off: null });
  });
  it("keeps Admins away from Owners", () => {
    expect(locksFor(make(), admin, [make()]).all).toBe("users.onlyOwner");
    expect(rolesFor(admin)).not.toContain("Owner");
    expect(rolesFor(owner)).toContain("Owner");
  });
  it("asks for a username and a long enough password", () => {
    expect(addProblem(" ", "x".repeat(12))).toBe("users.needName");
    expect(addProblem("ravi", "short")).toBe("users.needPassword");
    expect(addProblem("ravi", "x".repeat(12))).toBeNull();
  });
});

describe("people screen", () => {
  it("shows name, role and status", () => {
    const html = draw(<PeopleTable people={[make(), make({ id: "v1", username: "ravi", role: "Viewer", is_active: false })]} meId="o1" loading={false} onEdit={noop} />);
    for (const text of ["asha", "Owner", "ravi", "Viewer", "Can sign in", "Switched off", "Never"]) expect(html).toContain(text);
  });
  it("has an add panel", () => {
    const html = draw(<AddPersonForm me={admin} onDone={noop} />);
    expect(html).toContain('role="dialog"');
    for (const text of ["Username", "Password", "Add person"]) expect(html).toContain(text);
    expect(html).not.toContain('value="Owner"');
  });
  it("says why a control is disabled", () => {
    const mine = draw(<EditPersonForm person={make()} me={owner} people={[make(), make({ id: "o2" })]} onDone={noop} />);
    expect(mine).toContain("You cannot switch yourself off.");
    expect(mine).toContain("You cannot change your own role.");
    const theirs = draw(<EditPersonForm person={make()} me={admin} people={[make()]} onDone={noop} />);
    expect(theirs).toContain("Only an Owner can change an Owner.");
    expect(theirs).not.toContain("Set new password");
  });
});
