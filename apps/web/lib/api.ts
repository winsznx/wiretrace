import type { Envelope, Problem } from "./types";

export class ApiError extends Error {
  constructor(public problem: Problem) {
    super(problem.detail || problem.title);
  }
  get status() {
    return this.problem.status;
  }
}

let csrfToken = "";
export function setCsrf(token: string) {
  csrfToken = token;
}

const BASE = "/api/v1";

async function parse<T>(res: Response): Promise<Envelope<T>> {
  const type = res.headers.get("content-type") ?? "";
  if (!res.ok) {
    if (type.includes("json")) throw new ApiError((await res.json()) as Problem);
    throw new ApiError({
      type: "about:blank",
      title: res.status === 0 ? "Connection lost" : `Request failed (${res.status})`,
      status: res.status,
      detail: res.status >= 500 ? "Something went wrong. Retry in a moment." : res.statusText,
      code: "http_error",
      request_id: res.headers.get("x-request-id") ?? "",
    });
  }
  return (await res.json()) as Envelope<T>;
}

export async function apiGet<T>(path: string): Promise<Envelope<T>> {
  let res: Response;
  try {
    res = await fetch(BASE + path, { credentials: "same-origin", cache: "no-store" });
  } catch {
    throw new ApiError({ type: "about:blank", title: "Connection lost", status: 0, detail: "Connection lost. Reconnecting…", code: "offline", request_id: "" });
  }
  return parse<T>(res);
}

export async function apiSend<T>(method: "POST" | "PATCH" | "DELETE", path: string, body?: unknown, opts?: { idempotencyKey?: string }): Promise<Envelope<T>> {
  const headers: Record<string, string> = { "x-csrf-token": csrfToken };
  if (body !== undefined) headers["content-type"] = "application/json";
  if (opts?.idempotencyKey) headers["idempotency-key"] = opts.idempotencyKey;
  let res: Response;
  try {
    res = await fetch(BASE + path, { method, credentials: "same-origin", headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError({ type: "about:blank", title: "Connection lost", status: 0, detail: "Connection lost. Check that the Wiretrace API is running.", code: "offline", request_id: "" });
  }
  return parse<T>(res);
}

export const fetcher = async <T,>(path: string): Promise<Envelope<T>> => apiGet<T>(path);
