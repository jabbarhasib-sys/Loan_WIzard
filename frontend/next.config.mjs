// The browser only ever talks to this Next.js origin. Requests to /api/* are
// proxied to the FastAPI service, so the API needs no CORS configuration and its
// address stays a server-side setting.
const backendUrl = process.env.BACKEND_URL ?? "http://localhost:8000";

/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  output: "standalone",
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${backendUrl}/:path*` }];
  },
};

export default nextConfig;
