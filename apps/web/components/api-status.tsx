import type { ApiReadiness } from "@/lib/api-readiness";

const DESCRIPTIONS: Record<ApiReadiness, { label: string; detail: string }> = {
  ready: {
    label: "Ready",
    detail: "The API is running and its database is available.",
  },
  not_ready: {
    label: "Not ready",
    detail: "The API is running, but a dependency such as the database is unavailable.",
  },
  unreachable: {
    label: "Unreachable",
    detail: "The API did not respond. Is make dev running?",
  },
};

/** Shows the API readiness reported by `GET /health/ready`. */
export function ApiStatus({ readiness }: { readiness: ApiReadiness }) {
  const { label, detail } = DESCRIPTIONS[readiness];
  return (
    <section aria-labelledby="api-status-heading">
      <h2 id="api-status-heading">API status</h2>
      <p role="status" data-readiness={readiness}>
        <strong>{label}</strong>
      </p>
      <p>{detail}</p>
    </section>
  );
}
