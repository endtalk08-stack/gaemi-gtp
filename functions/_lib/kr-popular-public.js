// Reviewed first batch requested for the public news site; no private or raw AI records.
const publishedAt = '2026-12-21T16:49:00+09:00';
const articles = [
  [
    "005930",
    "삼성전자",
    "HBM 점유율 1위 전망",
    "시장조사업체 카운터포인트리서치는 삼성전자가 2027년 세계 HBM 출하량 점유율에서 1위에 오를 것으로 내다봤다.",
    "전망대로라면 삼성전자가 현재 선두인 SK하이닉스를 앞서게 된다.",
    "https://www.srtimes.kr/news/articleView.html?idxno=220965"
  ],
  [
    "053800",
    "안랩",
    "수출탑 수상",
    "안랩이 무역의 날 기념식에서 2,000만 달러 수출탑을 받았다.",
    "수상은 해외 수출 실적을 인정받은 것으로, 당일 주가 움직임과는 별개의 소식이다.",
    "https://www.job-post.co.kr/news/articleView.html?idxno=246732"
  ],
  [
    "",
    "엔키화이트햇",
    "해외 보안 계약",
    "엔키화이트햇이 해외 보안업체와 취약점을 발굴하는 연구 계약을 맺었다고 보도됐다.",
    "해외 보안 수주와 함께 상장 이후 보호예수 해제 물량에도 관심이 쏠렸다.",
    "https://www.topstarnews.net/news/articleView.html?idxno=16305926"
  ],
  [
    "",
    "삼미금속",
    "창원 생산시설 증설",
    "삼미금속이 창원 생산시설을 증설하고 있다.",
    "증설은 선박 엔진 부품 수요에 대응하기 위한 것으로 보도됐다.",
    "https://www.job-post.co.kr/news/articleView.html?idxno=246756"
  ],
  [
    "",
    "페스카로",
    "자동차·로봇 보안 부각",
    "페스카로의 자동차·로봇 사이버보안 사업에 관심이 쏠렸다.",
    "관련 보도에서는 로봇 보안 사업 협력도 주목할 소식으로 다뤘다.",
    "https://www.topstarnews.net/news/articleView.html?idxno=16305988"
  ],
  [
    "000660",
    "SK하이닉스",
    "반도체 설비투자 확대 전망",
    "AI 메모리 수요가 늘면서 SK하이닉스가 반도체 설비투자를 확대할 전망이라고 코리아헤럴드가 보도했다.",
    "삼성전자도 생산능력 확대를 추진하는 가운데 메모리 업계의 설비투자에 관심이 쏠리고 있다.",
    "https://www.koreaherald.com/article/10976134",
    "2026-12-21T17:49:00+09:00"
  ],
  [
    "005380",
    "현대차",
    "원격 진단 확대",
    "현대차가 내년부터 원격 진단 기술을 승용차 17개 차종으로 확대할 계획이라고 보도됐다.",
    "차량 상태를 미리 파악해 정비에 필요한 부품을 준비하고 대기 시간을 줄이려는 조치다.",
    "https://www.getnews.co.kr/news/articleView.html?idxno=891446",
    "2026-12-21T17:49:00+09:00"
  ],
  [
    "",
    "인터엑스",
    "코스닥 신규 상장",
    "AI 자율제조 기업 인터엑스가 코스닥에 상장했다.",
    "인터엑스는 울산과학기술원(UNIST) 학생창업기업 가운데 처음으로 상장한 사례다.",
    "https://www.dongascience.com/news/view/81503",
    "2026-12-21T17:49:00+09:00"
  ],
  [
    "",
    "다비오",
    "상장 이틀째 조정",
    "다비오 주가가 코스닥 상장 두 번째 거래일에 전 거래일보다 하락했다.",
    "장중 주가는 전날보다 낮아졌지만 공모가보다는 높은 수준을 유지했다.",
    "https://www.job-post.co.kr/news/articleView.html?idxno=246753",
    "2026-12-21T17:49:00+09:00"
  ]
];
export function krPopularPublished(now = Date.now()) {
  return articles.flatMap(([ticker, name, keyword, first, second, url, at = publishedAt], i) => {
    const published = Date.parse(at);
    if (now < published || now - published >= 86400000) return [];
    const body = first + '\n\n' + second;
    return {
      id:'macro:kr-popular-20261221-'+(i+1), category:'종목', source:'개미지티피', provider:'국내 인기순위',
      title:name+' · '+keyword, body, summary:body, body_only:true, article_format:'kr_popular_published_summary',
      keyword, headline_keyword:keyword, issues:[keyword], tickers:ticker ? [ticker] : [],
      url, published_at:at, markets:[]
    };
  });
}
