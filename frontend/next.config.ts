import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  output: "standalone", // Docker 상자에 필요한 파일만 모은다
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
