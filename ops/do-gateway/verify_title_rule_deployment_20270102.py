"""Read-only audit of exact deployed prompt source and active existing units."""
import pathlib,hashlib,ast,json,subprocess
root=pathlib.Path("/opt/gaemigtp-news/app")
rule="제목은 기사 핵심 사실만 8어절 이하로 작성하고, 원문 제목에 덧붙인 질문은 제외한다."
expected=json.loads("{\"backend/us_alpaca_private.py\":\"f77a6ece728f381802dae4e71f663b1da49d0f52\",\"backend/us_reuters_weekend.py\":\"e069b634351fc898c6a85d0a3f9847ec364ef64f\",\"backend/us_earnings_calls.py\":\"ff964a7328d53ce4bf48f49a0cf10c660f880207\",\"backend/us_sector_why_up.py\":\"06e2cee1a197b7cff2b908a9442e736b80f7e120\",\"backend/kr_sector_why_up.py\":\"718912587884d5aebd424a84452ebe987331bfbb\",\"backend/kr_popular_full10_test.py\":\"fa36ee43b897feefb373c6b295a4a731ba407a4e\",\"backend/us_beincrypto_ko.py\":\"789fe903d71c1c81c0f16bfa945d2e5ef6472f65\"}")
for name,sha in expected.items():
 p=root/name; b=p.read_bytes(); tree=ast.parse(b.decode(),filename=name)
 found=[n.value.value for n in tree.body if isinstance(n,ast.Assign) and isinstance(n.value,ast.Constant) and isinstance(n.value.value,str) and any(isinstance(t,ast.Name) and t.id in ("PROMPT","FEATURE_TITLE_PROMPT") for t in n.targets) and rule in n.value.value]
 git=hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
 print("TITLE_DEPLOY_CHECK="+json.dumps({"file":name,"match":git==sha,"rule_count":sum(v.count(rule) for v in found)},ensure_ascii=False),flush=True)
 assert git==sha and sum(v.count(rule) for v in found)==1
calendar=(root/"backend/us_econ_calendar.py").read_text()
assert not any(l.strip().startswith(("from backend.us_beincrypto_ko import","import backend.us_beincrypto_ko")) for l in calendar.splitlines())
print("BIC_SCHEDULE_ABSENT=true",flush=True)
for unit in ("gaemigtp-alpaca-private.service","gaemigtp-us-reuters-weekend.service","gaemigtp-us-popular-close.service","gaemigtp-us-sector-why-up.service","gaemigtp-kr-sector-why-up.service","gaemigtp-kr-popular-full10-test.service"):
 res=subprocess.run(["systemctl","show",unit,"-p","ActiveState","-p","SubState","-p","Type","-p","MainPID","-p","ExecMainStartTimestamp"],capture_output=True,text=True,timeout=5)
 print("TITLE_UNIT="+json.dumps({"unit":unit,"properties":dict(l.split("=",1) for l in res.stdout.splitlines() if "=" in l)},ensure_ascii=False),flush=True)
