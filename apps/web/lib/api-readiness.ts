/**
 * Asks the API whether it is ready to serve (`GET /health/ready`, spec §11).
 *
 * Only the HTTP status is used, so no response type is hand-written here. Typed API access
 * comes from the client generated from the OpenAPI schema (S07).
 */

export type ApiReadiness = "ready" | "not_ready" | "unreachable";

export const READINESS_TIMEOUT_MS = 3000;

/**
 * `ready` on 2xx; `not_ready` on any other HTTP status (503 means a dependency such as the
 * database is down); `unreachable` when no response arrives within `timeoutMs`.
 */
export async function checkApiReadiness(
  apiBaseUrl: URL,
  fetchFn: typeof fetch,
  timeoutMs: number = READINESS_TIMEOUT_MS,
): Promise<ApiReadiness> {
  let response: Response;
  try {
    response = await fetchFn(new URL("/health/ready", apiBaseUrl), {
      cache: "no-store",
      signal: AbortSignal.timeout(timeoutMs),
    });
  } catch {
    return "unreachable";
  }
  await response.body?.cancel(); // the body is not needed; release the connection
  return response.ok ? "ready" : "not_ready";
}
