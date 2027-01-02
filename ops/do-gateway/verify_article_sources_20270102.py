"""Read-only verification of source module hashes and active news unit states."""
import hashlib,json,pathlib,re,subprocess
root=pathlib.Path("/opt/gaemigtp-news/app")
files=["us_macro_news","kr_popular_full10_test","us_popular_close","us_market_ai","us_fed_own_news","us_bitcoin_own_news","us_earnings_calls","kr_sector_why_up","us_sector_why_up","kr_company_registry","data/industry_etf_rank_registry"]
for name in files:
    path=root/"backend"/(name+(".json" if name.startswith("data/") else ".py"))
    print("ARTICLE_SOURCE_HASH="+json.dumps({"path":str(path.relative_to(root)),"sha256":hashlib.sha256(path.read_bytes()).hexdigest()}),flush=True)
r=subprocess.run(["systemctl","list-units","--all","--type=service,timer","--no-legend","--plain","--no-pager"],capture_output=True,text=True,timeout=12)
names=[line.split()[0] for line in r.stdout.splitlines() if line and re.fullmatch(r"gaemigtp-(?:us-(?:market-ai|econ-calendar|macro-news|earnings[^ .]*|fed[^ .]*|bitcoin[^ .]*|popular-close|sector-why-up)|kr-(?:popular-full10-test(?:-\d+)?|market-close-ai|sector-why-up|company-registry))\.(?:timer|service)",line.split()[0])]
for name in names:
    p=subprocess.run(["systemctl","show",name,"--property=LoadState,ActiveState,SubState,UnitFileState,ActiveEnterTimestamp,NextElapseUSecRealtime"],capture_output=True,text=True,timeout=8)
    print("ARTICLE_SOURCE_UNIT="+json.dumps({"unit":name,"properties":dict(line.split("=",1) for line in p.stdout.splitlines() if "=" in line)}),flush=True)
