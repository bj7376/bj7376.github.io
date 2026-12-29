import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // baked bird assets are requested with a content hash (?v=…), so browsers may keep them forever
  async headers() {
    return [{ source: "/birds/:file((?!birds\\.json).*)", headers: [{ key: "Cache-Control", value: "public, max-age=31536000, immutable" }] }];
  },
  images: {
    remotePatterns: [
      { protocol: "https", hostname: "cdn.download.ams.birds.cornell.edu" },
      { protocol: "https", hostname: "macaulaylibrary.org" },
      { protocol: "https", hostname: "lh3.googleusercontent.com" },
    ],
  },
};

export default nextConfig;
