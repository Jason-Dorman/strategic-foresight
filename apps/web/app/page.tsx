import { connection } from "next/server";

import { ApiStatus } from "@/components/api-status";
import { checkApiReadiness } from "@/lib/api-readiness";
import { apiBaseUrl } from "@/lib/config";

/** Placeholder home page (S02): reports whether the API is ready. The dashboard comes in S21. */
export default async function HomePage() {
  await connection(); // render on every request: readiness is live, never prerendered at build
  const readiness = await checkApiReadiness(apiBaseUrl(), fetch);
  return (
    <main>
      <h1>Foresight Engine</h1>
      <p>Local runtime skeleton. Research views arrive in later build steps.</p>
      <ApiStatus readiness={readiness} />
    </main>
  );
}
