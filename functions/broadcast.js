// 방송 화면 주소 /broadcast: 첫 화면(frontend/index.html)을 바꾸지 않고 그대로 보여 준다.
// 주소창은 /broadcast 로 남고, index.html 안의 상대 경로(css/…, shell/…)는 / 기준으로 그대로 읽힌다.
// 같은 사이트라 localStorage(위젯 배치·방송 설정)도 첫 화면과 같이 쓴다.
export async function onRequestGet({ request, env }) {
  const url = new URL(request.url);
  // /broadcast/ 처럼 끝에 / 가 붙으면 상대 경로가 /broadcast/css/… 로 깨지므로 /broadcast 로 보낸다.
  if (url.pathname !== '/broadcast') {
    url.pathname = '/broadcast';
    return Response.redirect(url.toString(), 308);
  }
  url.pathname = '/';
  url.search = '';
  return env.ASSETS.fetch(new Request(url.toString(), request));
}
