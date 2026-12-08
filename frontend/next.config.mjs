/** @type {import('next').NextConfig} */
const config = {
  poweredByHeader: false,
  devIndicators: false,
  async rewrites() {
    const origin = (
      process.env.BACKEND_ORIGIN || "http://127.0.0.1:8000"
    ).replace(/\/$/, "");
    return [{ source: "/api/:path*", destination: origin + "/api/:path*" }];
  },
};
export default config;
