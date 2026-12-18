const API_TARGET = process.env.SAMPATI_API_URL ?? "http://127.0.0.1:8000";
const isDev = process.env.NODE_ENV !== "production";

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: "export",
  images: { unoptimized: true },
  trailingSlash: true,
  // Static export has no rewrites. In dev only, forward /api to uvicorn (D24).
  ...(isDev
    ? { rewrites: async () => [{ source: "/api/:path*", destination: `${API_TARGET}/api/:path*` }] }
    : {}),
};

export default nextConfig;
