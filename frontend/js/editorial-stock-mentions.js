/* Registered stock, market, sector and theme mentions: one short name cue per spoken occurrence.
 * Supertonic returns a WAV, not word timestamps. Timing is estimated from the
 * actual spoken text, duration and available speech envelope, and rendered from
 * the audio element's currentTime rather than a wall-clock timer. */
(function(){
'use strict';
const shortBrands=new Set(['애플','메타','인텔','기아','구글','우버','보잉','샤오미','퀄컴','안랩','AMD','ASML','TSMC','Arm','ARM','SK하이닉스','테슬라','엔비디아','NVDA','AVGO','MSFT','TSLA','AAPL','PLTR','SOXL','SOXS','TSM','MU','INTC','GOOGL','GOOG']);
const ambiguousSymbols=new Set(['AI','IT','US','UK','EU','ETF','CEO','CFO','GPU','CPU','USD','KRW','FED','FOMC','CPI','PMI','EPS','IPO','NATO']);
const norm=s=>String(s||'').trim().toUpperCase().replace(/^\$/,'').replace(/\.(?:O|N|K)$/,'');
const escaped=s=>s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
const particle='(?:의|은|는|이|가|을|를|와|과|도|에|에서|로|으로|께|에게|보다|만|까지|부터|에선|이랑|랑|등|주식|주가|주)';
// These spelling variants belong to existing verified ticker identities, not
// newly inferred companies. Only explicit ticker context admits new English forms.
const stockNameVariants=Object.freeze({
 XOM:['엑슨모빌','엑손모빌','Exxon Mobil','ExxonMobil'],
 JPM:['JP모건','제이피모간 체이스','JPMorgan','JPMorgan Chase','JPMorgan Chase & Co.'],
 ANT:['앤트로픽','앤스로픽','Anthropic']
});
const koreanName=alias=>/[가-힣]/u.test(alias)&&/^[A-Za-z0-9가-힣\s]+$/u.test(alias)&&alias.replace(/\s/g,'').length>=3;
const stockAliasKey=alias=>alias.replace(/\s+/g,'').toLowerCase();
// Korean company names often acquire or lose spaces in translated articles.
// Preserve word boundaries and actual offsets; never match an unregistered root.
const stockAliasPattern=alias=>koreanName(alias)?(alias.replace(/\s+/g,'').match(/[A-Za-z0-9]+|[가-힣]/gu)||[]).map(escaped).join('\\s*'):alias.split(/\s+/).map(escaped).join('\\s*');
const stockAliases=(entry,symbol,name)=>[name,...(entry.aliases||[]),...(stockNameVariants[symbol]||[]).filter(alias=>entry.explicit||!/^[A-Za-z]/.test(alias)||symbol==='ANT')];
function collect(text, entries, terms=[]){
 const spoken=String(text||''), candidates=new Map();
 for(const entry of entries||[]){
  const symbol=norm(entry.symbol),name=String(entry.name||'').trim();
  if(!/^(?:[A-Z][A-Z0-9.-]{0,14}|[0-9][0-9A-Z]{5})$/.test(symbol)||!name)continue;
  const aliases=stockAliases(entry,symbol,name);
  if((entry.explicit||shortBrands.has(symbol))&&/^[A-Z][A-Z0-9.-]{1,14}$/.test(symbol)&&!ambiguousSymbols.has(symbol))aliases.push(symbol);
  for(let alias of aliases){
   alias=String(alias||'').trim();if(!alias)continue;
   if(/^[A-Za-z0-9.\-]+$/.test(alias)){
    if(ambiguousSymbols.has(alias.toUpperCase())||(!shortBrands.has(alias)&&alias.length<3))continue;
    // An isolated ticker is a stronger signal than a substring, but common
    // English words/codes are accepted only as pre-registered aliases.
    if(!entry.explicit&&!shortBrands.has(alias))continue;
   }else if(alias.replace(/\s/g,'').length<3&&!entry.explicit&&!shortBrands.has(alias))continue;
   const key=stockAliasKey(alias),existing=candidates.get(key);
   // Ambiguous aliases must not invent a specific ticker. Prefer a verified
   // related article ticker; otherwise drop the ambiguous alias.
   if(existing&&existing.symbol!==symbol){
    if(entry.explicit&&!existing.explicit)candidates.set(key,{symbol,name,alias,explicit:true});
    else if(!existing.explicit||entry.explicit)candidates.set(key,{ambiguous:true,explicit:Boolean(existing.explicit||entry.explicit)});
   }else if(!existing)candidates.set(key,{symbol,name,alias,explicit:Boolean(entry.explicit)});
  }
 }
 const matches=[];
 for(const v of candidates.values()){
  if(v.ambiguous)continue;
  const ascii=/^[A-Za-z0-9.\-]+$/.test(v.alias);
  const tail=ascii?'(?=$|[^A-Za-z0-9])':'(?=$|[^가-힣A-Za-z0-9]|'+particle+'(?=$|[^가-힣A-Za-z0-9]))';
  const head=ascii?'(^|[^A-Za-z0-9가-힣])':'(^|[^가-힣A-Za-z0-9])';
  const pattern=new RegExp(head+'('+stockAliasPattern(v.alias)+')'+tail,ascii&&(!v.explicit||v.alias===v.symbol)?'g':'gi');
  for(const m of spoken.matchAll(pattern)){
   const offset=m.index+m[1].length;
   matches.push({symbol:v.symbol,name:v.name,offset,length:m[2].length});
  }
 }
 // Registered compounds are spoken as separate concepts, not one giant pop.
 // The market/indicator names remain whole (e.g. 원·달러 환율, 시카고 PMI).
 const termAliases=new Map(),compounds=new Map();
 const allowedKinds=['market','sector','theme','indicator','keyword'];
 const compact=label=>label.replace(/[·ㆍ\s]/g,'').toLowerCase();
 const onlyWithinCompound=new Set(['기업','서비스','완화','정책','관리','기술']);
 const addAlias=(alias,kind)=>{
  alias=String(alias||'').trim();if(!alias)return;
  const key=alias.toLowerCase();if(!termAliases.has(key))termAliases.set(key,{alias,kind});
 };
 for(const entry of terms||[]){
  if(!['sector','theme'].includes(entry?.kind))continue;
  const label=String(entry.label||'').trim(),parts=label.split(/[·ㆍ]/).map(x=>x.trim()).filter(Boolean);
  if(parts.length<2)continue;
  const key=compact(label);if(!compounds.has(key))compounds.set(key,{parts,kind:entry.kind});
  for(const part of parts)if(!onlyWithinCompound.has(part))addAlias(part,entry.kind);
 }
 for(const entry of terms||[]){
  if(!allowedKinds.includes(entry?.kind))continue;
  for(const raw of [entry.label,...(entry.aliases||[])]){
   const label=String(raw||'').trim();if(!label)continue;
   if(['sector','theme'].includes(entry.kind)&&compounds.has(compact(label)))continue;
   for(const alias of [label,label.replace(/[·ㆍ]/g,' ')])addAlias(alias,entry.kind);
  }
 }
 const head='(^|[^가-힣A-Za-z0-9])';
 const koreanTail='(?=$|[^가-힣A-Za-z0-9]|'+particle+'(?=$|[^가-힣A-Za-z0-9]))';
 const keywordTail='(?=$|[^가-힣A-Za-z0-9]|'+particle+'(?=$|[^가-힣A-Za-z0-9])|(?:하|해|했|되|됐|당하|당해|당했)[가-힣]{0,7}(?=$|[^가-힣A-Za-z0-9])|(?:이(?:다|었[가-힣]{0,5}|고|며|라[가-힣]{0,4})|입니다|인)(?=$|[^가-힣A-Za-z0-9]))';
 // A compound may be written with a dot, space, or no separator. Capture the
 // individual word offsets even in the joined spelling (e.g. 우주항공).
 for(const {parts,kind} of compounds.values()){
  const pattern=new RegExp(head+'('+parts.map(p=>'('+escaped(p)+')').join('[·ㆍ\\s]*')+')'+koreanTail,'gi');
  for(const m of spoken.matchAll(pattern)){
   let from=0;const base=m.index+m[1].length;
   for(let i=0;i<parts.length;i++){
    const word=m[i+3],index=m[2].indexOf(word,from);
    matches.push({symbol:kind+':'+parts[i],name:word,offset:base+index,length:word.length});from=index+word.length;
   }
  }
 }
 for(const {alias,kind} of termAliases.values()){
  const ascii=/^[A-Za-z0-9.\-&]+$/.test(alias);
  const tail=ascii?'(?=$|[^A-Za-z0-9])':kind==='keyword'?keywordTail:koreanTail;
  const pattern=new RegExp(head+'('+escaped(alias)+')'+tail,'gi');
  for(const m of spoken.matchAll(pattern)){
   const offset=m.index+m[1].length;
   // A currency amount is not itself a dollar-market mention.
   if(kind==='market'&&m[2]==='달러'&&/(?:\d|[억만조천백십])\s*$/.test(spoken.slice(0,offset)))continue;
   matches.push({symbol:kind+':'+alias,name:m[2],offset,length:m[2].length});
  }
 }
 matches.sort((a,b)=>a.offset-b.offset||b.length-a.length);
 const out=[];let end=-1;
 for(const m of matches){
  // The owner excludes this generic standalone word; specific registered
  // phrases (e.g. 국방 사이버보안 인증) still keep their full label.
  if(m.name.trim()==='인증')continue;
  if(m.offset<end)continue;
  end=m.offset+m.length;
  // Suppress overlapping aliases of the same written occurrence only.
  // The same company can be spoken more than once and must pop each time.
  out.push(m);
 }
 return out;
}
// Full-article word pops use the original spoken offsets. Only the visual
// label drops a proven particle; unrecognized/ambiguous words stay intact.
const popNouns=new Set(('하이퍼스케일러 알파벳 앤트로픽 앤스로픽 마이크로소프트 틱톡 유튜브 메타 제미나이 캘리포니아 캘리포니아주 유럽연합 캄보디아 캐나다 북한 중국 일본 한국 미국 대만 라이칭더 총통 별개성 세계 스타클라우드 연방통신위원회 궤도 공간 컴퓨팅 구축 시설 처리 능력 확장성 프로젝트 이정표 노력 참여 관심 접근 권한 차단 복원 프로토콜 시스템 안정성 조치 발사시설 계획 목표 허브 기능 제안 단계 지역 루이지애나 주지사 랜리 요금제 시간당 예약 자원 의지 가정용 충전기 커넥터 데이터베이스 블루투스 주파수 충전 출력 신제품 표준 의무화 설치 증권 집단소송 북부지방법원 원고 행동 외국 정보기관 연관성 수출통제 회피 관계 내각 고려 인식 무기 희망 대화 교류 양안 격차 양측 민생 평화 현상 공동 인민 당선인 타결 최근 이번 현재 오늘 어제 내일 올해 내년 단기 장기 기간 시각 횟수 사건 사고 캠페인 표적 위협 사이버 사이버보안 문제 체계 환경 심리 플랫폼 콘텐츠 미디어 소셜미디어 법률 법원 연방법원 규제법 보호법 소송 판결 아동 미성년자 안전 개인정보 보호 고객 사용자 데이터 수집 지침 전문성 솔루션 제공업체 파트너 파트너사 네트워크 생태계 준비도 서비스 방식 정보 인프라 분야 채용 자사 파틸 국제유가 긴장 지정학 암호화폐 최고가 하락선 기준선 상승선 국적 개인 남성 사기 조직 검찰 이체 혐의 자금세탁 피해자 기회 범죄 수사 당국 협력 연결 점 공급업체 시험 요구 의무 절차 예정 컴플라이언스 사업 신뢰도 사회적 긍정적 부정적 직접적 지정학적 기술적 외교적 법적 경제적 단기적 장기적 공급망 산업적 구조적 반도체 하락세 상승세 인버스 배율 전략 책정 모델 코드 유출 침해 핵심 요인 관측 관망 기대감 우려 재료 정책 규제 통신 의료 헬스케어 바이오 제약 부동산 금융 에너지 소재 산업재 방산 원전 전력 배터리 이차전지 운송 항공운송 해운 원자력 태양광 풍력 철강 금속 구리 희토류 지표 분류 매출액 영업이익 순이익 이익률 가이던스 실적발표 시장금리 국채수익률 안전자산 외환 변동성 투자심리 여론 조사 개표 투표 대통령 장관 연방정부 중앙은행 은행 총재 의장 위원 정책위원 위원회 회의록 결의안 법안 예산 세수 세금 세제 관세 협정 협약 조약 제재 수출 수입 무역수지 고용보고서 신규 실업수당 소비자 생산자 제조업 서비스업 구매관리자 PMI CPI PCE FOMC GDP PPI JOLTS NFP ECB STEM 한국은행 연방준비제도 연준 금리선물 선물 옵션 현물 만기 시총 시가총액 순익 매출원가 분기실적 연간실적 예상치 전망치 목표치 목표가격 기업소개 재무 재무제표 자본 자본금 주식수 시가총액 기술 미래 현금 부채 비율 주주총회 부동산 채무 대출 예금 적금 신용 채무불이행 디폴트 연체 위험 프리미엄 스프레드 비트코인 이더리움 이더 ETF 현물ETF 순유출액 순유입액 기관투자자 소매투자자 암호자산 거래소 채굴 채굴자 채굴량 고래 지갑 청산 레버리지 공매도 차입 재고 원유재고 유전 정유 정제소 연료 원자재 운임 물류 항만 유통 공급망 생산시설 공장 공정 생산능력 생산량 재고량 판매량 출하량 납품 수주 주문 계약금 계약액 세부 사항 근거 자료 발표일 공시일 공개일 인수합병 인수자 합병회사 합작법인 자회사 계열사 기업집단 사업부 사업부문 신규사업 경쟁사 기술력 시장점유율 브랜드 플랫폼 소프트웨어 하드웨어 장비 기기 반도체 웨이퍼 패키징 파운드리 반도체칩 AI칩 서버 클라우드 하이퍼스케일러 삼성전자 SK하이닉스 엔비디아 애플 테슬라 반도체 모바일 D램 DRAM DDR HBM 낸드 메모리 칩 구매 가격 인상 인하 상승 하락 급등 급락 반등 감소 증가 수요 공급 공급망 투자 매출 매출액 순이익 영업이익 실적 발표 전망 가이던스 목표주가 주가 주식 주식시장 증시 시장 나스닥 코스피 코스닥 지수 섹터 업종 테마 종목 기업 회사 제조업 제조 용량 경쟁 인프라 데이터센터 데이터 AI 인공지능 소프트웨어 하드웨어 자동차 모빌리티 우주 항공 전자부품 디스플레이 보안 해킹 성장 산업 제품 원가 비용 부담 마진 부품 소비자 전자 업체 업계 전반 트렌드 압력 변화 심화 완화 구조 요인 영향 해석 여지 배경 경쟁력 판매 판매량 생산 생산량 확대 축소 수익 수익률 이익 실적치 예상 추정치 기대 기대감 우려 불안 불확실성 전망치 상회 하회 부합 금리 기준금리 국채 채권 국채금리 달러 원달러 환율 유가 원유 금 가격 원자재 비트코인 이더리움 가상자산 수급 순유입 순유출 자금 거래량 거래대금 PER PBR EPS RSI ETF 연준 의사록 회의 금리인상 금리인하 물가 인플레이션 고용 실업률 임금 소비 생산자물가 소비자물가 지표 관세 정책 무역 협상 합의 계약 중단 거래 규제 반영 진입 도입 철회 승인 거부 수용 연장 지연 재개 종료 시작 추진 검토 확인 공개 개선 악화 집중 강화 약화 촉진 제한 확정 확보 조정 대응 예상 전망 경제 경기 재정 통화 트럼프 정부 미국 한국 중국 일본 유럽 한국경제 외신 뉴스 기사 기관 시장조사기관 전문가 기업가 작가 화가 국가 공급가 판매가 인상가 매수가 매도가 취득가 투자가 평가 투자자 금융 금융기관 은행 증권사 자산 부채 기준 이번 이달 지난달 올해 내년 오늘 어제 현재 대상 원인 이유 결과 사실 내용 설명 핵심 항목 상황 시점 시간 기간 분기 하반기 상반기 상장 거래소 보고서 집계 자료 연구 보고 발표치 수치 규모 퍼센트 포인트 가능성 리스크 평가 가치 기업가치 투자심리 실질금리 소매판매 상장사 주주 배당 자사주 공시 임원 안전자산 위험자산 규정 매수 매도 순매수 순매도 매수세 매도세 매도압력 수익성 회복 공급과잉 재고 재고량').split(/\s+/));
const popParticle=/^(?:이나|나|당|으로부터|로부터|에서의|으로의|로의|와의|과의|까지의|부터의|만의|만은|만도|와도|과도|이라는|라는|이라고|라고|에게서|한테서|에서는|에서도|에게는|에게도|으로는|으로도|로는|로도|까지는|까지도|부터는|부터도|보다는|와는|과는|에는|에도|에서|에게|한테|으로|까지|부터|보다|처럼|께서|이랑|은|는|이|가|을|를|의|와|과|에|로|도|만|랑)$/u;
// In ad-like word mode, discard reporting/connecting boilerplate only.
// Retain negatives, conditions and meaningful native verbs instead of
// turning them into false positive claims. Action nouns are displayed as
// the actual written root (심화되는 → 심화), never a guessed synonym.
const popActions=new Set(('차단 복원 구축 확장 제기 등록 등재 설정 출시 설치 충족 입증 발생 지목 포함 유사 시도 관리 겨냥 제시 체포 연루 제공 약속 운영 진행 연결 강조 패소 승소 시행 저지 변경 요구 작용 충족 획득 인정 선정 정렬 설계 기여 취득 개편 도입 인수 합병 개선 악화 완화 확대 축소 배제 확장 감사 제거 매각 유지 규제 조정 강화 제한 정지 중단 재개 상승 하락 급등 급락 반등 감소 증가 인상 인하 수요 공급 투자 성장 제조 생산 구매 판매 경쟁 심화 완화 변화 반영 합의 협상 발표 공개 예상 전망 상회 하회 부합 중단 재개 종료 시작 도입 진입 승인 거부 철회 연장 지연 체결 계약 확정 추진 검토 확인 개선 악화 강화 약화 제한 촉진 확보 조정 대응 회복 해킹 보안 규제 매수 매도 상장 순매수 순매도 지급 인수 합병 발행 상향 하향 인하 지지 반대 채택 수용 절감 경신 기록 초과 달성 발생 유지 적용 감소 증가 포함 제외 보류 대체 전환').split(/\s+/));
const popActionEnding=/^(?:하는|하다|한다|한|할|하며|하면서|하기|하게|하여|해|해서|했다|했다고|했고|했으며|했지만|했다는|하는지|합니다|했습니다|하고|되는|되다|된다|된|될|되며|되면서|되기|되도록|된다고|되어|되었다|되었으며|되었습니다|됩니다|되고|돼|돼서|됐다|됐고|됐다고|됐으며|됐지만|된다는|되는지|한데|된다는|되었다고|되었고|되었지만|되었는지|됐다는|된다고|받은|받았다|받으며|해온|하며|하고|하게|했던|되어서|된것)$/u;
const popFiller=/^(?:전해졌(?:다|으며|고|다고|습니다)|전해진(?:다|다고)|전해지(?:는|며)|전했다|전했습니다|전한다고|따르면|따라서|가운데|두고|데|것|것으로|것으로는|것이다|것입니다|것이며|보여준다|보여줍니다|밝혔다|밝혔습니다|밝혔으며|설명했다|설명했습니다|말했다|말했습니다|이라고\s*말했다)$/u;
const numberUnit=/^(?:퍼센트|포인트|달러|원|유로|엔|위안|주|배|건|개|명|년|월|일|시간|분|초|억|만|조|백만|천만|십억|백억|천억)$/u;
const koreanNumber=/^[영공일이삼사오육칠팔구십백천만억조경점]+$/u;
const englishStop=/^(?:a|an|the|to|of|and|or|as|by|at|on|for|in|is|are|was|were|be|been|from|with|that|this|it|not)$/iu;
// Additional matching is deliberately restricted to the full-article editor.
// Verified name/alias spans may contain multiple words or joined spelling. A
// company remains one cue, displayed exactly as spoken (not the canonical name).
function fullRegistryStocks(source,entries){
 const aliases=new Map();
 for(const entry of entries||[]){
  const symbol=norm(entry.symbol),name=String(entry.name||'').trim();
  if(!/^(?:[A-Z][A-Z0-9.-]{0,14}|[0-9][0-9A-Z]{5})$/.test(symbol)||!name)continue;
  const known=stockAliases(entry,symbol,name);
  if((entry.explicit||shortBrands.has(symbol))&&/^[A-Z][A-Z0-9.-]{1,14}$/.test(symbol)&&!ambiguousSymbols.has(symbol))known.push(symbol);
  for(const raw of known){
   const alias=String(raw||'').trim();if(!alias)continue;
   const ascii=/^[A-Za-z0-9.\-]+$/.test(alias);
   if(ascii&&(ambiguousSymbols.has(alias.toUpperCase())||englishStop.test(alias)||alias.length<3&&!entry.explicit&&!shortBrands.has(alias)))continue;
   if(!ascii&&alias.replace(/\s/g,'').length<3&&!entry.explicit&&!shortBrands.has(alias))continue;
   const key=stockAliasKey(alias),prior=aliases.get(key);
   if(prior&&prior.symbol!==symbol){
    if(entry.explicit&&!prior.explicit)aliases.set(key,{symbol,alias,explicit:true});
    else if(!prior.explicit||entry.explicit)aliases.set(key,{ambiguous:true,explicit:Boolean(prior.explicit||entry.explicit)});
   }else if(!prior)aliases.set(key,{symbol,alias,explicit:Boolean(entry.explicit)});
  }
 }
 const suffix=popParticle.source.slice(1,-1);
 const tail='(?=$|[^가-힣A-Za-z0-9]|(?:'+suffix+'|(?:주식|주가|주)(?:'+suffix+')?)(?=$|[^가-힣A-Za-z0-9]))';
 const out=[];
 for(const hit of aliases.values()){
  if(hit.ambiguous)continue;
  const pattern=new RegExp('(^|[^가-힣A-Za-z0-9])('+stockAliasPattern(hit.alias)+')'+tail,'giu');
  for(const match of source.matchAll(pattern)){
   const offset=match.index+match[1].length;
   out.push({symbol:hit.symbol,name:match[2],offset,length:match[2].length});
  }
 }
 return out;
}
const stockSymbol=/^(?:[A-Z][A-Z0-9.-]{0,14}|[0-9][0-9A-Z]{5})$/u;
const mixedNumber=/^[-+]?\d[\d,.]*(?:[십백천만억조경]+(?:\d[\d,.]*)?)*(?:%|퍼센트|포인트|원|달러|배|년|월|일)?$/u;
function fullSpeechMentions(text,registered=[],entries=[]){
 const source=String(text||'');
 // English-only untranslated articles must not turn every verb/connective into
 // a visual noun. Keep registered company names and known financial terms.
 const englishDominant=(source.match(/[A-Za-z]/g)||[]).length>Math.max(40,(source.match(/[가-힣]/g)||[]).length*2);
 const tokens=Array.from(source.matchAll(/[^\s·ㆍ()[\]{}]+/gu),m=>{
  const prefix=m[0].match(/^[,.;:!?…，。！？'"“”‘’(\[]+/u)?.[0].length||0;
  const word=m[0].replace(/^[,.;:!?…，。！？'"“”‘’(\[]+|[,.;:!?…，。！？'"“”‘’)\]]+$/gu,'');
  return {word,offset:m.index,length:m[0].length,start:m.index+prefix,end:m.index+prefix+word.length};
 });
 const stocks=[...(registered||[]).filter(h=>stockSymbol.test(h.symbol||'')),...fullRegistryStocks(source,entries)]
  .filter(h=>Number.isInteger(h.offset)&&Number.isInteger(h.length)&&h.offset>=0&&h.length>0&&h.offset+h.length<=source.length)
  .sort((a,b)=>a.offset-b.offset||b.length-a.length);
 const out=[];
 for(let k=0;k<tokens.length;k++){
  const {word,offset,length,start,end}=tokens[k];
  const next=tokens[k+1]?.word||'',prev=tokens[k-1]?.word||'';
  const stock=stocks.find(h=>h.offset===start);
  if(stock){
   const stockEnd=stock.offset+stock.length;
   let last=k;while(tokens[last+1]&&tokens[last+1].start<stockEnd)last++;
   const name=source.slice(stock.offset,stockEnd);
   const tokenEnd=tokens[last].offset+tokens[last].length;
   const attached=source.slice(stockEnd,tokens[last].end).match(/^(주가|주식)(.*)$/u);
   if(attached&&(!attached[2]||popParticle.test(attached[2]))){
    out.push({symbol:'word:'+offset,name,offset,length:stockEnd-offset});
    out.push({symbol:'word:'+stockEnd,name:attached[1],offset:stockEnd,length:tokenEnd-stockEnd});
   }else out.push({symbol:'word:'+offset,name,offset,length:tokenEnd-offset});
   k=last;continue;
  }
  // A genuine noun, a verified registry token, or a number/unit is
  // required. Do not fall back to displaying an unclassified verb/adverb.
  if(!word||popFiller.test(word)||word==='인증'||/^(?:인증)(?:을|이|은|는|과|의|에|으로)$/u.test(word))continue;
  if(/^(?:없다|없었다|없습니다|없으며|없다며|없음)$/u.test(word)){out.push({symbol:'word:'+offset,name:'없음',offset,length});continue;}
  if(/(?:않|못)/u.test(word)&&!popNouns.has(word))continue;
  let name='';
  if(popNouns.has(word)||popActions.has(word)||numberUnit.test(word))name=word;
  // In a destination-specific investment phrase, 가 is the subject particle.
  // Keep the independently meaningful noun 투자가 in other contexts.
  if(word==='투자가'&&/^(?:미국|한국|중국|대만|국내|해외|현지|신규)$/u.test(prev))name='투자';
  if(mixedNumber.test(word))name=word;
  if(koreanNumber.test(word)&&(word.length>=2||numberUnit.test(next)||koreanNumber.test(prev)&&prev.length>=2||next==='점'&&/^[영공일이삼사오육칠팔구]$/u.test(tokens[k+2]?.word||'')))name=word;
  // TTS reads decimal fractions one digit at a time. Preserve every digit only
  // in a confirmed numeric sequence following a spoken decimal point.
  if(/^[영공일이삼사오육칠팔구]$/u.test(word)){
   let j=k-1;while(j>=0&&/^[영공일이삼사오육칠팔구]$/u.test(tokens[j].word))j--;
   if(j>0&&tokens[j].word==='점'&&(koreanNumber.test(tokens[j-1].word)||mixedNumber.test(tokens[j-1].word)))name=word;
  }
  if(word==='약'&&(koreanNumber.test(next)||mixedNumber.test(next)))name=word;
  if(!name){
   const candidates=[];
   const latin=word.match(/^[A-Za-z][A-Za-z0-9.&-]*/u)?.[0];
   if(latin&&!englishStop.test(latin)&&(!englishDominant||popNouns.has(latin)))candidates.push(latin);
   for(const hit of registered||[]){
    const hitEnd=hit.offset+hit.length;
    if(hit.offset<=start&&hitEnd>start)candidates.push(source.slice(start,Math.min(hitEnd,end)));
   }
   for(let i=word.length;i>=1;i--){
    const base=word.slice(0,i);
    if(popNouns.has(base)||popActions.has(base)||(base.endsWith('들')&&popNouns.has(base.slice(0,-1)))||numberUnit.test(base)||mixedNumber.test(base))candidates.push(base);
   }
   candidates.sort((a,b)=>b.length-a.length);
   for(const base of candidates){
    if(base==='인증'||!base)continue;
    const suffix=word.slice(base.length);
    if(!suffix||popParticle.test(suffix)||((popActions.has(base)||!popNouns.has(base))&&popActionEnding.test(suffix))||(/^적(?:으로(?:는|도)?|인|이며|이다|이고)?$/u.test(suffix)&&['단기','장기','부정','긍정','지정학','기술','경제','사회','법','직접','구조','산업'].includes(base))){
     name=base;break;
    }
   }
  }
  if(name)out.push({symbol:'word:'+offset,name,offset,length});
 }
 return out;
}
function weights(text){
 const prefix=[0];
 for(let i=0;i<text.length;i++){
  const c=text[i],w=/[가-힣]/.test(c)?1:/[A-Z0-9]/.test(c)?1.3:/[a-z]/.test(c)?.8:/[.!?。;]/.test(c)?2.4:/[,，:]/.test(c)?1.1:/\s/.test(c)?.22:.4;
  prefix.push(prefix[i]+w);
 }
 return prefix;
}
function cues(text,mentions,duration,envelope,step=.06,hold=false){
 if(!Number.isFinite(duration)||duration<=0)return [];
 const prefix=weights(String(text||'')),total=prefix[prefix.length-1]||1;
 // Reuse voice envelope if already decoded. Quiet consonants retain weight;
 // extended silence consumes less of the spoken-text timeline.
 let audioWeights=null;
 if(Array.isArray(envelope)&&envelope.length>3&&envelope.length*step>=duration*.85){
  audioWeights=[0];for(const mouth of envelope)audioWeights.push(audioWeights.at(-1)+(mouth==='closed'?.35:1));
 }
 function at(f){
  if(!audioWeights)return f*duration;
  const target=f*audioWeights.at(-1);let lo=0,hi=audioWeights.length-1;
  while(lo<hi){const m=(lo+hi)>>>1;if(audioWeights[m]<target)lo=m+1;else hi=m;}
  return Math.min(duration,lo*step);
 }
 // The pop takes a short moment to visibly enter. Start its cue 150ms
 // ahead of the estimated speech boundary; taper at the beginning so close
 // initial words cannot be collapsed into one cue at t=0.
 const out=(mentions||[]).map(m=>{const boundary=at((prefix[m.offset]||0)/total);return {...m,start:boundary-Math.min(.15,boundary*.5)};});
 return out.map((m,i)=>({...m,end:Math.min(duration,hold?Infinity:m.start+2,out[i+1]?.start??Infinity),interrupted:Boolean(out[i+1]&&(hold||out[i+1].start<m.start+2))})).filter(m=>m.end>m.start);
}
function active(cues,time){
 if(!Number.isFinite(time)||time<0)return null;
 const cue=(cues||[]).find(c=>c.start<=time&&time<c.end);if(!cue)return null;
 return {symbol:cue.symbol,name:cue.name,age:time-cue.start,remaining:cue.end-time,interrupted:cue.interrupted===true};
}
window.GaemiGTPEditorialStockMentions=Object.freeze({collect,cues,active,fullSpeechMentions});
}());
