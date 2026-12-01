import { describe, expect, it, vi } from "vitest";

import { checkApiReadiness } from "@/lib/api-readiness";

const BASE = new URL("http://127.0.0.1:8000");

function respondingWith(status: number): typeof fetch {
  return vi.fn<typeof fetch>(async () => new Response(null, { status }));
}

describe("checkApiReadiness", () => {
  it("is ready when the API answers 200", async () => {
    await expect(checkApiReadiness(BASE, respondingWith(200))).resolves.toBe("ready");
  });

  it("is not ready when the API answers 503 (a dependency is down)", async () => {
    await expect(checkApiReadiness(BASE, respondingWith(503))).resolves.toBe("not_ready");
  });

  it("is not ready on any other error status", async () => {
    await expect(checkApiReadiness(BASE, respondingWith(500))).resolves.toBe("not_ready");
  });

  it("is unreachable when the request fails", async () => {
    const refused = vi.fn<typeof fetch>(async () => {
      throw new TypeError("fetch failed");
    });

    await expect(checkApiReadiness(BASE, refused)).resolves.toBe("unreachable");
  });

  it("is unreachable when the API does not answer in time", async () => {
    const hanging = vi.fn<typeof fetch>(
      (_input, init) =>
        new Promise<Response>((_resolve, reject) => {
          init?.signal?.addEventListener("abort", () => reject(init.signal?.reason));
        }),
    );

    await expect(checkApiReadiness(BASE, hanging, 10)).resolves.toBe("unreachable");
  });

  it("asks the unversioned readiness endpoint and bypasses every cache", async () => {
    const fetchFn = respondingWith(200);

    await checkApiReadiness(new URL("http://api.local:9000/ignored/path"), fetchFn);

    const [input, init] = vi.mocked(fetchFn).mock.calls[0] ?? [];
    expect(String(input)).toBe("http://api.local:9000/health/ready");
    expect(init?.cache).toBe("no-store");
  });
});
