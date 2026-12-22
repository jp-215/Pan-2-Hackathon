/** Typed fetch wrapper — every service hook goes through this. */

const BASE = ""; // same origin in prod; Vite proxy in dev

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      detail = body.detail ?? JSON.stringify(body);
    } catch {
      /* non-JSON error body */
    }
    throw new ApiError(res.status, detail);
  }
  // A 200 with HTML means /api never reached the backend: the dev server's SPA
  // fallback answered instead (proxy not active / backend not on :8000).
  const type = res.headers.get("content-type") ?? "";
  if (!type.includes("application/json")) {
    throw new ApiError(
      res.status,
      `Expected JSON from ${new URL(res.url).pathname} but got ${type || "no content type"}. ` +
        "Is the backend running on :8000? In dev, restart `npm run dev` from client/ so the Vite proxy is active.",
    );
  }
  return res.json() as Promise<T>;
}

export const api = {
  get: <T>(path: string) => fetch(`${BASE}${path}`).then((r) => handle<T>(r)),
  post: <T>(path: string, body: unknown) =>
    fetch(`${BASE}${path}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then((r) => handle<T>(r)),
};

/** Rendered clip paths come back as local paths like "out/monk_seal/..." */
export const clipUrl = (path: string) => `/${path.replace(/^\/?/, "")}`;
