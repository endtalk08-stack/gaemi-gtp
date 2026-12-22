// Verified Korean issuer business profiles; stored once by ticker and reused, not appended to article copy.
// Source URL is retained for maintenance, not emitted as a replacement for the original article link.
const profiles = [
  ["451760", "컨텍", "", [], "위성 지상국을 설계·구축하고 위성 데이터 수신·처리·분석 서비스를 제공하는 기업이다.", "https://contec.kr/ko/about/group/"],
  ["273940", "데스틴파워", "", [], "에너지저장장치(ESS)용 전력변환장치와 연료전지 인버터를 개발·제조하는 기업이다.", "https://www.destinpower.com/products"],
  ["034020", "두산에너빌리티", "", [], "원자력과 화력발전소의 핵심 발전 설비를 제작하고 발전소 건설 및 정비 사업을 하는 기업이다.", "https://www.doosanenerbility.com/kr/business/plant_epc"],
  [
    "054920",
    "한컴위드",
    "사이버보안",
    ["전자 인증", "데이터 암호화"],
    "전자 인증과 데이터 암호화 솔루션을 제공하는 기업이다.",
    "https://hancomwith.com/secure/img/HancomxAIMS.pdf#page=24"
  ],
  [
    "005930",
    "삼성전자",
    "반도체",
    [
      "HBM",
      "DRAM",
      "파운드리"
    ],
    "메모리·시스템 반도체를 생산하고 스마트폰과 TV, 생활가전도 만드는 전자 기업이다.",
    "https://news.samsung.com/kr/fast-facts"
  ],
  [
    "000660",
    "SK하이닉스",
    "반도체",
    [
      "HBM",
      "DRAM",
      "NAND·플래시"
    ],
    "고대역폭 메모리(HBM), D램, 낸드플래시를 생산하는 메모리 반도체 기업이다.",
    "https://product.skhynix.com/home.go"
  ],
  [
    "005380",
    "현대차",
    "자동차·모빌리티",
    [
      "전기차",
      "수소차"
    ],
    "승용차와 상용차를 제조·판매하고 배터리 전기차와 수소전기차도 생산하는 완성차 기업이다.",
    "https://www.hyundai.com/worldwide/ko/company/innovation/electrification"
  ],
  [
    "480200",
    "인터엑스",
    "AI·소프트웨어",
    [
      "산업용 소프트웨어",
      "스마트팩토리"
    ],
    "제조 현장에 AI를 적용하는 소프트웨어와 생산 공정 디지털 전환 컨설팅을 제공한다.",
    "https://kind.krx.co.kr/external/2026/12/17/000868/20261217001975/70760.htm"
  ],
  [
    "053800",
    "안랩",
    "사이버보안",
    [
      "엔드포인트 보안",
      "사이버 침해 대응"
    ],
    "백신 소프트웨어 V3를 비롯해 단말과 네트워크를 보호하는 보안 제품 및 서비스를 제공한다.",
    "https://company.ahnlab.com/kr/company/business.do"
  ],
  [
    "0091L0",
    "엔키화이트햇",
    "사이버보안",
    [
      "사이버 침해 대응"
    ],
    "기업의 보안 취약점을 점검하고 대응을 지원하는 통합 보안 플랫폼 OFFen을 제공한다.",
    "https://kind.krx.co.kr/external/2026/12/09/000413/20261209001508/70760.htm"
  ],
  [
    "0012G0",
    "다비오",
    "AI·소프트웨어",
    [
      "데이터 분석"
    ],
    "위성·항공 영상 등 여러 공간데이터를 AI로 분석해 지도와 공간 정보를 만드는 기업이다.",
    "https://dabeeo.com/business"
  ],
  [
    "012210",
    "삼미금속",
    "기계·산업장비",
    [
      "정밀금속부품",
      "자동차 부품",
      "조선 기자재"
    ],
    "상용차와 중장비, 선박 엔진에 쓰이는 중대형 단조 부품을 생산하는 기업이다.",
    "https://kind.krx.co.kr/external/2026/11/13/000936/20261113002007/11013.htm"
  ],
  [
    "0015S0",
    "페스카로",
    "사이버보안",
    [
      "자동차 전장"
    ],
    "자동차 사이버보안 소프트웨어와 차량 전자제어기를 개발하는 모빌리티 솔루션 기업이다.",
    "https://www.fescaro.com/kr/fescaro/event.php?bgu=view&cate=5&idx=524"
  ]
];
const byName = new Map(profiles.map(row => [row[1],row]));
export function krPopularCompanyMetadata(name) {
  const row = byName.get(name);
  if (!row) return {};
  const [code, , sector, themes, intro] = row;
  return {tickers:[code], company_profiles:{[code]:intro}, ...(sector ? {related_sectors:[sector]} : {}), ...(themes.length ? {related_themes:[...themes]} : {})};
}
