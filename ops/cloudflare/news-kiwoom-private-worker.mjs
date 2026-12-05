const routes = new Set([
  "/market/trading-value", "/market/us-industries",
  "/market/us-etf-quotes", "/market/us-industry-etf-quotes", "/ws/us-live-quotes",
]);
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.origin !== "https://news-quotes.internal" || request.method !== "GET" || !routes.has(url.pathname)) {
      return new Response(null, {status: 404});
    }
    // The private binding dials loopback. This name is only the TLS certificate identity.
    const upstream = new URL("https://quotes.gaemigtp.com");
    upstream.pathname = url.pathname;
    upstream.search = url.search;
    return env.KIWOOM.fetch(new Request(upstream, {
      method: "GET", headers: request.headers, redirect: "manual",
    }));
  },
};
