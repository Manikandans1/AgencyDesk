export default {
  esbuild: { jsx: "automatic" },
  server: { proxy: { "/api": { target: "http://localhost:8000", rewrite: (p) => p.slice(4) } } },
};
