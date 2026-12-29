"""Activate the verified 2026-12-29 domestic center selection only after a complete read-only quote batch."""
import json,os,shlex,sys,tempfile
from pathlib import Path
sys.path.insert(0,"/opt/gaemigtp-news/app")
from backend.providers.kiwoom_kr_sectors import CENTER_REP_PATH,center_representatives,unified_fixed_quotes
from backend.providers.broadcast_etf_ranks import auth
MANIFEST=json.loads(r'''{"version":1,"as_of":"2026-12-29T14:25:23.343260+09:00","universe":"registered_kr_primary_sector_and_legacy_group_members","groups":[{"label":"반도체","stocks":[{"ticker":"005930","name":"삼성전자","market_cap":10570072,"source":"KIS ETF 구성"},{"ticker":"000660","name":"SK하이닉스","market_cap":8213005,"source":"KIS ETF 구성"}]},{"label":"전자부품·디스플레이","stocks":[{"ticker":"009150","name":"삼성전기","market_cap":683821,"source":"KIS ETF 구성"},{"ticker":"066570","name":"LG전자","market_cap":275903,"source":"KIS ETF 구성"},{"ticker":"011070","name":"LG이노텍","market_cap":84127,"source":"KIS 현재가"}]},{"label":"로봇·자동화","stocks":[{"ticker":"277810","name":"레인보우로보틱스","market_cap":103789,"source":"KIS ETF 구성"},{"ticker":"108490","name":"로보티즈","market_cap":42179,"source":"KIS ETF 구성"},{"ticker":"454910","name":"두산로보틱스","market_cap":38698,"source":"KIS ETF 구성"}]},{"label":"자동차·모빌리티","stocks":[{"ticker":"005380","name":"현대차","market_cap":646006,"source":"KIS ETF 구성"},{"ticker":"000270","name":"기아","market_cap":423793,"source":"KIS ETF 구성"},{"ticker":"012330","name":"현대모비스","market_cap":413175,"source":"KIS ETF 구성"}]},{"label":"2차전지","stocks":[{"ticker":"373220","name":"LG에너지솔루션","market_cap":824850,"source":"KIS ETF 구성"},{"ticker":"006400","name":"삼성SDI","market_cap":361936,"source":"KIS ETF 구성"}]},{"label":"AI·소프트웨어","stocks":[{"ticker":"018260","name":"삼성에스디에스","market_cap":227796,"source":"KIS ETF 구성"},{"ticker":"307950","name":"현대오토에버","market_cap":131909,"source":"KIS ETF 구성"},{"ticker":"064400","name":"LG씨엔에스","market_cap":99308,"source":"KIS ETF 구성"}]},{"label":"전력·전기설비","stocks":[{"ticker":"010120","name":"LS ELECTRIC","market_cap":242100,"source":"KIS ETF 구성"},{"ticker":"298040","name":"효성중공업","market_cap":214651,"source":"KIS ETF 구성"},{"ticker":"267260","name":"HD현대일렉트릭","market_cap":208713,"source":"KIS ETF 구성"},{"ticker":"015760","name":"한국전력공사","market_cap":176540,"source":"KIS 현재가"}]},{"label":"사이버보안","stocks":[{"ticker":"053800","name":"안랩","market_cap":42475,"source":"KIS 현재가"},{"ticker":"0091L0","name":"엔키화이트햇","market_cap":11277,"source":"KIS 현재가"}]},{"label":"데이터센터 인프라","stocks":[{"ticker":"000500","name":"가온전선","market_cap":69084,"source":"KIS ETF 구성"},{"ticker":"093320","name":"케이아이엔엑스","market_cap":8623,"source":"KIS 현재가"},{"ticker":"083450","name":"GST","market_cap":7867,"source":"KIS 현재가"}]},{"label":"원자력","stocks":[{"ticker":"034020","name":"두산에너빌리티","market_cap":358714,"source":"KIS ETF 구성"},{"ticker":"052690","name":"한전기술","market_cap":31952,"source":"KIS ETF 구성"}]},{"label":"지주회사","stocks":[{"ticker":"402340","name":"SK스퀘어","market_cap":932703,"source":"KIS 현재가"},{"ticker":"034730","name":"SK","market_cap":380639,"source":"KIS 현재가"},{"ticker":"005490","name":"POSCO홀딩스","market_cap":223065,"source":"KIS ETF 구성"}]}]}''')
for line in Path("/var/lib/gaemigtp-news/kis.env").read_text().splitlines():
    for part in shlex.split(line,comments=True):
        if "=" in part:
            name,value=part.split("=",1)
            if name in ("KIS_APP_KEY","KIS_APP_SECRET"):os.environ.setdefault(name,value)
before=center_representatives()
if before and before["as_of"]>=MANIFEST["as_of"]:
    raise SystemExit("newer selection already present; no replacement")
tmp=None
try:
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=CENTER_REP_PATH.parent,prefix=".kr-center-reps-",delete=False) as f:
        tmp=Path(f.name);json.dump(MANIFEST,f,ensure_ascii=False,separators=(",",":"))
    if center_representatives(tmp)!=MANIFEST:raise RuntimeError("invalid_manifest")
    symbols={s["ticker"] for g in MANIFEST["groups"] for s in g["stocks"]}
    quotes=unified_fixed_quotes(credentials=auth(),symbols=symbols)
    if set(quotes)!=symbols:raise RuntimeError("preflight_missing_live_quote")
    os.chmod(tmp,0o644)
    os.replace(tmp,CENTER_REP_PATH)
    assert center_representatives()==MANIFEST
    print("CAP_ACTIVATED="+json.dumps({"as_of":MANIFEST["as_of"],"groups":len(MANIFEST["groups"]),"quotes":len(quotes),"symbols":sorted(symbols)},ensure_ascii=False),flush=True)
finally:
    if tmp:tmp.unlink(missing_ok=True)
