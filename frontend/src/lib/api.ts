import type { components } from "@/lib/api-types";
import { serverText } from "@/lib/i18n";
import { useAuth } from "@/stores/auth";

export const API_BASE = "/api/v1";

export type ApiResult<T> = { ok: true; data: T } | { ok: false; status: number; error: string };

interface Envelope<T> {
  data: T | null;
  error: string | null;
}

/** Login and refresh reply, generated from the backend OpenAPI file. */
export type TokenReply = components["schemas"]["TokenOut"];

interface RequestOptions {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  /** Skip the refresh and retry step (used by login and refresh themselves). */
  noRefresh?: boolean;
  /** Sent as the Idempotency-Key header, so a repeated change is applied once. */
  idempotencyKey?: string;
}

const NETWORK_ERROR_STATUS = 0;
const UNAUTHORIZED = 401;

let refreshing: Promise<boolean> | null = null;

async function send(path: string, opts: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = {};
  const token = useAuth.getState().accessToken;
  if (token) headers.Authorization = `Bearer ${token}`;
  if (opts.idempotencyKey) headers["Idempotency-Key"] = opts.idempotencyKey;
  if (opts.body !== undefined) headers["Content-Type"] = "application/json";
  return fetch(`${API_BASE}${path}`, {
    method: opts.method ?? "GET",
    headers,
    credentials: "include",
    body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
  });
}

async function unwrap<T>(res: Response): Promise<ApiResult<T>> {
  let body: Envelope<T> | null = null;
  try {
    body = (await res.json()) as Envelope<T>;
  } catch {
    body = null;
  }
  if (res.ok && body && body.error === null && body.data !== null) {
    return { ok: true, data: body.data };
  }
  return { ok: false, status: res.status, error: serverText(body?.error ?? res.statusText) };
}

async function refreshOnce(): Promise<boolean> {
  const res = await send("/auth/refresh", { method: "POST" });
  const result = await unwrap<TokenReply>(res);
  if (!result.ok) {
    useAuth.getState().clear();
    return false;
  }
  useAuth.getState().setSession(result.data.user, result.data.access_token);
  return true;
}

function refreshShared(): Promise<boolean> {
  refreshing ??= refreshOnce().finally(() => {
    refreshing = null;
  });
  return refreshing;
}

/** Call the API. On 401 it refreshes the token once, then retries once. */
export async function api<T>(path: string, opts: RequestOptions = {}): Promise<ApiResult<T>> {
  try {
    let res = await send(path, opts);
    if (res.status === UNAUTHORIZED && !opts.noRefresh) {
      if (await refreshShared()) res = await send(path, opts);
    }
    return await unwrap<T>(res);
  } catch {
    return { ok: false, status: NETWORK_ERROR_STATUS, error: "network" };
  }
}

export async function login(username: string, password: string): Promise<ApiResult<TokenReply>> {
  const result = await api<TokenReply>("/auth/login", {
    method: "POST",
    body: { username, password },
    noRefresh: true,
  });
  if (result.ok) useAuth.getState().setSession(result.data.user, result.data.access_token);
  return result;
}

/** Aivaura's own sign in: password and phone code. To anyone else the server answers "not found". */
export async function providerLogin(username: string, password: string, code: string): Promise<ApiResult<TokenReply>> {
  const result = await api<TokenReply>("/provider/login", { method: "POST", body: { username, password, code }, noRefresh: true });
  if (result.ok) useAuth.getState().setSession(result.data.user, result.data.access_token);
  return result;
}

export async function logout(): Promise<void> {
  await api<Record<string, never>>("/auth/logout", { method: "POST", noRefresh: true });
  useAuth.getState().clear();
}

/** Try to restore a session after a page reload, using the refresh cookie. */
export async function restoreSession(): Promise<boolean> {
  return refreshShared();
}
