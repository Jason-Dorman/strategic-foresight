import { describe, expect, it } from "vitest";

import { DEFAULT_API_BASE_URL, apiBaseUrl } from "@/lib/config";

describe("apiBaseUrl", () => {
  it("defaults to the API on loopback", () => {
    expect(apiBaseUrl({}).href).toBe(new URL(DEFAULT_API_BASE_URL).href);
  });

  it("treats a blank value as unset", () => {
    expect(apiBaseUrl({ API_BASE_URL: "  " }).href).toBe(new URL(DEFAULT_API_BASE_URL).href);
  });

  it("uses API_BASE_URL when set", () => {
    expect(apiBaseUrl({ API_BASE_URL: "http://127.0.0.1:9100" }).port).toBe("9100");
  });

  it("rejects a non-http scheme", () => {
    expect(() => apiBaseUrl({ API_BASE_URL: "file:///etc/passwd" })).toThrow(/http/);
  });

  it("rejects a value that is not a URL", () => {
    expect(() => apiBaseUrl({ API_BASE_URL: "not a url" })).toThrow();
  });
});
