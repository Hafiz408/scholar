/** @type {import('next').NextConfig} */
const nextConfig = {
  // Gzip buffers the SSE streams, so answers would arrive all at once.
  compress: false,
  // The proxy gives up after 30s by default; long plans and final tests take longer.
  // It also cuts uploads off at 10 MB by default; books may be up to 50 MB.
  experimental: { proxyTimeout: 180_000, proxyClientMaxBodySize: '55mb' },
  // Do not 308-strip trailing slashes before applying rewrites. Without this,
  // `/api/knowledge/` is redirected to `/api/knowledge`, then proxied to the
  // backend without a slash, which FastAPI 307-redirects to an absolute
  // cross-origin URL (`http://host:8000/knowledge/`) — triggering a CORS
  // failure in the browser. Keeping the slash lets the proxy pass straight through.
  skipTrailingSlashRedirect: true,
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"}/:path*`,
      },
    ];
  },
};

export default nextConfig;
