import type { MetadataRoute } from "next";

export const dynamic = "force-static";

const publicPaths = ["/", "/privacy/", "/terms/", "/programmes/"];

export default function sitemap(): MetadataRoute.Sitemap {
  const origin = process.env.NEXT_PUBLIC_SITE_URL ?? "https://campusmatch-mu.vercel.app";
  return publicPaths.map((path) => ({
    url: new URL(path, origin).toString(),
    changeFrequency: path === "/" ? "weekly" : "yearly",
  }));
}
