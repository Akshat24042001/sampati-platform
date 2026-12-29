import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { api, login } from "@/lib/api";
import { useAuth } from "@/stores/auth";

const USER = { id: "u1", username: "asha", role: "owner", permissions: [], features: {}, technical: true };
const HTTP_OK = 200;
const HTTP_UNAUTHORIZED = 401;
const HTTP_BAD_REQUEST = 400;

function reply(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

function tokenReply(token: string): Response {
  return reply(HTTP_OK, {
    data: { access_token: token, token_type: "bearer", expires_in: 900, user: USER },
    error: null,
  });
}

describe("api", () => {
  const fetchMock = vi.fn<typeof fetch>();

  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
    useAuth.getState().clear();
  });
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("unwraps data and sends the bearer token", async () => {
    useAuth.getState().setSession(USER, "tok1");
    fetchMock.mockResolvedValueOnce(reply(HTTP_OK, { data: { status: "ok" }, error: null }));
    const result = await api<{ status: string }>("/health");
    expect(result).toEqual({ ok: true, data: { status: "ok" } });
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/health");
    expect((init?.headers as Record<string, string>).Authorization).toBe("Bearer tok1");
  });

  it("unwraps an error message", async () => {
    fetchMock.mockResolvedValueOnce(reply(HTTP_BAD_REQUEST, { data: null, error: "Name is required" }));
    const result = await api("/things", { method: "POST", body: {} });
    expect(result).toEqual({ ok: false, status: HTTP_BAD_REQUEST, error: "Name is required" });
  });

  it("refreshes once on 401 and retries with the new token", async () => {
    useAuth.getState().setSession(USER, "old");
    fetchMock
      .mockResolvedValueOnce(reply(HTTP_UNAUTHORIZED, { data: null, error: "expired" }))
      .mockResolvedValueOnce(tokenReply("new"))
      .mockResolvedValueOnce(reply(HTTP_OK, { data: { n: 1 }, error: null }));
    const result = await api<{ n: number }>("/things");
    expect(result).toEqual({ ok: true, data: { n: 1 } });
    expect(fetchMock).toHaveBeenCalledTimes(3);
    const [refreshUrl, refreshInit] = fetchMock.mock.calls[1];
    expect(refreshUrl).toBe("/api/v1/auth/refresh");
    expect(refreshInit?.credentials).toBe("include");
    const retryHeaders = fetchMock.mock.calls[2][1]?.headers as Record<string, string>;
    expect(retryHeaders.Authorization).toBe("Bearer new");
    expect(useAuth.getState().accessToken).toBe("new");
  });

  it("signs out and does not loop when the refresh fails", async () => {
    useAuth.getState().setSession(USER, "old");
    fetchMock
      .mockResolvedValueOnce(reply(HTTP_UNAUTHORIZED, { data: null, error: "expired" }))
      .mockResolvedValueOnce(reply(HTTP_UNAUTHORIZED, { data: null, error: "no session" }));
    const result = await api("/things");
    expect(result.ok).toBe(false);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(useAuth.getState().user).toBeNull();
  });

  it("keeps the token in memory only after login", async () => {
    fetchMock.mockResolvedValueOnce(tokenReply("t9"));
    const result = await login("asha", "pw");
    expect(result.ok).toBe(true);
    expect(useAuth.getState().accessToken).toBe("t9");
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});
