/**
 * Server-side web configuration, read from the process environment.
 *
 * `API_BASE_URL` has no `NEXT_PUBLIC_` prefix, so Next.js never ships it to the browser: the
 * page calls the API from the server. `make dev` sets it from `FORESIGHT_API_HOST` and
 * `FORESIGHT_API_PORT`.
 */

export const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

type Environment = Readonly<Record<string, string | undefined>>;

/** The API's base URL. Throws if `API_BASE_URL` is set but is not an http(s) URL. */
export function apiBaseUrl(env: Environment = process.env): URL {
  const configured = env.API_BASE_URL?.trim();
  const url = new URL(configured ? configured : DEFAULT_API_BASE_URL);
  if (url.protocol !== "http:" && url.protocol !== "https:") {
    throw new Error("API_BASE_URL must be an http or https URL");
  }
  return url;
}
