/** @type {import('next').NextConfig} */
const nextConfig = {
  // It would cover the menu of the page.
  devIndicators: { appIsrStatus: false },
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: `${process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:5000'}/api/:path*`,
      },
    ];
  },
  webpack: (config) => {
    // Monaco editor requires these
    config.resolve.fallback = {
      ...config.resolve.fallback,
      fs: false,
      path: false,
    };
    return config;
  },
};

module.exports = nextConfig;