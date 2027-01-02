/* Presentation-only industry labels. Keep official classification, news grouping,
   ETF membership, returns and source records unchanged. The ETF labels and
   member sets below are from backend/data/industry_etf_rank_registry.json
   registry_as_of 2027-01-01; the tests reject membership drift. */
(function(){
 'use strict';
 const aliases=Object.freeze({
  "기타 금속/광물": "금속·광물",
  "구리 광산": "구리",
  "패키지 소프트웨어": "소프트웨어",
  "특수 통신": "통신",
  "주요 통신사": "통신",
  "무선 통신": "통신",
  "인터넷 소프트웨어/서비스": "인터넷",
  "인터넷 소매": "온라인 소매",
  "도매 유통업체": "도매유통",
  "광고/마케팅 서비스": "광고·마케팅",
  "바이오테크놀로지": "바이오",
  "화학: 특수": "특수화학",
  "화학: 농업": "농업화학",
  "화학: 주요 복합": "복합화학",
  "컴퓨터 프로세싱 하드웨어": "컴퓨터 하드웨어",
  "컴퓨터 통신": "네트워크 장비",
  "자동차 부품: OEM": "자동차 부품",
  "자동차 애프터마켓": "자동차 부품·정비",
  "스틸": "철강",
  "코울": "석탄",
  "레일로드": "철도",
  "트러킹": "화물운송",
  "에어라인즈": "항공",
  "항공/운수": "항공운송",
  "항공우주 및 방위산업": "항공우주·방산",
  "토바코": "담배",
  "텍스타일": "섬유",
  "홈빌딩": "주택건설",
  "어패럴/풋웨어": "의류·신발",
  "일렉트로닉스/어플라이언스": "전자·가전",
  "컨테이너/패키징": "용기·포장",
  "브로드캐스팅": "방송",
  "무비/엔터테인먼트": "영화·엔터",
  "레크리에이션 제품": "레저용품",
  "레스토랑": "외식",
  "부동산 투자 신탁": "리츠",
  "가스 유통업체": "가스 유통",
  "가정/개인 위생용품": "생활·위생용품",
  "주요 은행": "은행",
  "지역 은행": "지역은행",
  "계약 시추": "시추 서비스",
  "공구 및 하드웨어": "공구·철물",
  "관리의료": "관리형 의료",
  "금융 출판/서비스": "금융정보 서비스",
  "금융/렌탈/리스": "금융·리스",
  "기타 (Miscellaneous)": "",
  "농산물/제분": "농산물·제분",
  "데이터 처리 서비스": "데이터 처리",
  "병원/간호 관리": "병원·간호",
  "보험 중개인/서비스": "보험 중개",
  "사무용품/소모품": "사무용품",
  "상업 인쇄 / 서식": "상업 인쇄",
  "생명/건강 보험": "생명·건강보험",
  "석유 및 가스 생산": "석유·가스 생산",
  "석유 및 가스 파이프라인": "석유·가스 운송",
  "수도 사업체": "수도",
  "식품 유통업체": "식품 유통",
  "식품: 육류/어류/유제품": "육류·수산·유제품",
  "식품: 주요 다각화": "종합식품",
  "식품: 특산품/과자": "식품·제과",
  "약국 체인": "약국",
  "엔지니어링 및 건설": "엔지니어링·건설",
  "유전 서비스/장비": "유전 서비스",
  "음료: 무알코올": "음료",
  "음료: 알콜류": "주류",
  "의료 유통업체": "의료 유통",
  "의료/간호 서비스": "의료·간호",
  "의류/신발 소매업": "의류·신발 소매",
  "의약품: 기타": "의약품",
  "의약품: 일반의약품": "일반의약품",
  "의약품: 주요": "의약품",
  "전력 회사": "전력",
  "전자 부품 유통업체": "전자부품 유통",
  "전자 장비/기기": "전자장비",
  "전자제품/가전제품 매장": "전자·가전 소매",
  "정보 기술 서비스": "IT 서비스",
  "정유/마케팅": "정유·유통",
  "출판: 도서/잡지": "도서·잡지 출판",
  "출판: 신문": "신문",
  "카지노/게임": "카지노·게임",
  "카탈로그/전문 유통": "전문 유통",
  "케이블/위성 티비": "케이블·위성방송",
  "투자은행/중개사": "증권·투자은행",
  "트럭/건설/농기계": "트럭·건설·농기계",
  "펄프 및 제지": "펄프·제지",
  "호텔/리조트/크루즈 라인": "호텔·리조트·크루즈",
  "홈 인테리어 체인점": "인테리어 소매"
});
 const etfIndustries=Object.freeze({
  "COPX": "구리 광산",
  "GDX": "금광",
  "XME": "금속·광산",
  "BOTZ": "로봇",
  "IYR": "리츠",
  "LIT": "리튬·배터리",
  "WOOD": "목재",
  "PAVE": "미국 인프라",
  "XBI": "바이오",
  "SMH": "반도체",
  "KIE": "보험",
  "BUG": "사이버보안",
  "XRT": "소매",
  "IGV": "소프트웨어",
  "PHO": "수자원",
  "TPYP": "에너지 인프라",
  "URA": "우라늄",
  "IYT": "운송",
  "XOP": "원유·가스 탐사생산",
  "NLR": "원자력",
  "OIH": "유전서비스",
  "SIL": "은광",
  "KBE": "은행",
  "IHI": "의료기기",
  "FDN": "인터넷",
  "XHB": "주택건설",
  "IAI": "증권",
  "KRE": "지역은행",
  "FCG": "천연가스 기업",
  "SLX": "철강",
  "SKYY": "클라우드",
  "TAN": "태양광",
  "IYZ": "통신",
  "JETS": "항공산업",
  "ITA": "항공우주·방산",
  "IHF": "헬스케어 서비스",
  "SOXL": "반도체",
  "SOXS": "반도체"
});
 const memberGroups=Object.freeze({
  "COPX": [
    "FCX",
    "SCCO",
    "IE"
  ],
  "GDX": [
    "NEM",
    "AU",
    "GFI",
    "RGLD",
    "CDE",
    "HMY",
    "HL",
    "SSRM",
    "BVN",
    "AUGO"
  ],
  "SIL": [
    "CDE",
    "HL",
    "SSRM",
    "BVN",
    "HYMC",
    "SSMR",
    "MUX"
  ]
});
 const labelFor=value=>{const name=String(value||'').trim();return Object.hasOwn(aliases,name)?aliases[name]:name;};
 function labelsForStock(symbol,values){
   const key=String(symbol||'').trim().toUpperCase();
   const original=[...new Set((Array.isArray(values)?values:[]).filter(x=>typeof x==='string'&&x.trim()).map(x=>x.trim()))];
   if(Object.hasOwn(etfIndustries,key))return [labelFor(etfIndustries[key])];
   const result=[];
   for(const value of original){
     // Exact copper ETF membership, or COPR's primary project (issuer confirmed),
     // is required. Other "기타 금속/광물" companies are not guessed to be copper.
     // COPR issuer: https://www.idaho-copper.com/investor-presentation/
     if(['기타 금속/광물','귀금속'].includes(value)&&(key==='COPR'||memberGroups.COPX.includes(key))){result.push('구리');continue;}
     if(value==='귀금속'){
       const matches=['GDX','SIL'].filter(code=>memberGroups[code].includes(key));
       if(matches.length){result.push(...matches.map(code=>labelFor(etfIndustries[code])));continue;}
     }
     // IonQ primary business: https://www.ionq.com/company
     if(key==='IONQ'&&value==='컴퓨터 프로세싱 하드웨어'){result.push('양자컴퓨터');continue;}
     result.push(labelFor(value));
   }
   return [...new Set(result.filter(Boolean))];
 }
 window.GaemiGTPIndustryDisplayNames=Object.freeze({labelFor,labelsForStock});
})();
