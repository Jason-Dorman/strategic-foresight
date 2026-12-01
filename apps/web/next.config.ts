import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  reactStrictMode: true,
  // Otherwise `next dev` writes an AGENTS.md into the working tree on every start.
  agentRules: false,
};

export default nextConfig;
