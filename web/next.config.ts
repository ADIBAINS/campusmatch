import type { NextConfig } from "next";

const api = process.env.INTERNAL_API_URL ?? "http://127.0.0.1:8000";
const staticExport = process.env.CAMPUSMATCH_STATIC_EXPORT === "1";
const buildRevision = process.env.NEXT_PUBLIC_BUILD_REVISION
  ?? process.env.VERCEL_GIT_COMMIT_SHA
  ?? process.env.GITHUB_SHA
  ?? "unknown";

const config: NextConfig = {
  env: { NEXT_PUBLIC_BUILD_REVISION: buildRevision },
  devIndicators: false,
  experimental: { useTypeScriptCli: false, workerThreads: true, webpackBuildWorker: false, cpus: 2 },
  ...(staticExport ? { output: "export", trailingSlash: true } : {
    async rewrites() { return [{ source: "/v1/:path*", destination: `${api}/v1/:path*` }]; },
  }),
};
export default config;
