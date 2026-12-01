import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { ApiStatus } from "@/components/api-status";
import type { ApiReadiness } from "@/lib/api-readiness";

afterEach(cleanup);

describe("ApiStatus", () => {
  it.each<[ApiReadiness, string]>([
    ["ready", "Ready"],
    ["not_ready", "Not ready"],
    ["unreachable", "Unreachable"],
  ])("labels the %s state as %s", (readiness, label) => {
    render(<ApiStatus readiness={readiness} />);

    expect(screen.getByRole("status").textContent).toBe(label);
  });
});
