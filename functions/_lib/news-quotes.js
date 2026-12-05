const paths = new Set([
  "/market/trading-value",
  "/market/us-industries",
  "/market/us-etf-quotes",
  "/market/us-industry-etf-quotes",
  "/ws/us-live-quotes",
]);

export async function forwardNewsQuotes({request, env}) {
  const url = new URL(request.url);
  if (request.method !== "GET" || !paths.has(url.pathname)) {
    return new Response(null, {status: 405});
  }
  if (!env.NEWS_QUOTES) {
    return Response.json({ok: false, error: "quote_origin_unavailable"}, {status: 503});
  }
  const headers = new Headers({Accept: "application/json"});
  if (url.pathname === "/ws/us-live-quotes") {
    if (request.headers.get("Upgrade")?.toLowerCase() !== "websocket" ||
        request.headers.get("Origin") !== url.origin) {
      return new Response(null, {status: 403});
    }
    headers.set("Upgrade", "websocket");
    headers.set("Origin", url.origin);
    const protocol = request.headers.get("Sec-WebSocket-Protocol");
    if (protocol) headers.set("Sec-WebSocket-Protocol", protocol);
  }
  try {
    return await env.NEWS_QUOTES.fetch(new Request(
      "https://news-quotes.internal" + url.pathname + url.search,
      {method: "GET", headers, redirect: "manual"},
    ));
  } catch {
    return Response.json({ok: false, error: "quote_origin_unavailable"}, {status: 502});
  }
}
