import type { NextConfig } from "next";

// Pages read live data per request behind secret tokens, so they are fully dynamic (no cache components).
const nextConfig: NextConfig = {
  async headers() {
    return [{ source: "/(.*)", headers: [{ key: "X-Robots-Tag", value: "noindex, nofollow" }, { key: "Referrer-Policy", value: "no-referrer" }, { key: "Cache-Control", value: "private, no-store" }] }];
  },
};
export default nextConfig;
