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
  ]
];
export function krPopularPublished(now = Date.now()) {
  const published = Date.parse(publishedAt);
  if (now < published || now - published >= 86400000) return [];
  return articles.map(([ticker, name, keyword, first, second, url], i) => {
    const body = first + '\n\n' + second;
    return {
      id:'macro:kr-popular-20261221-'+(i+1), category:'종목', source:'개미지티피', provider:'국내 인기순위',
      title:name+' · '+keyword, body, summary:body, body_only:true, article_format:'kr_popular_published_summary',
      keyword, headline_keyword:keyword, issues:[keyword], tickers:ticker ? [ticker] : [],
      url, published_at:publishedAt, markets:[]
    };
  });
}
