#!/usr/bin/env python3
"""Read-only verification that the public macro-news route serves the reanalysed wire keywords."""
import json
import urllib.request

EXPECTED = {
    "8e1c4f052d48d3c5": "일본은행 단칸 소규모 제조업 비제조업 업황 지수 1991년 8월 이후 최고치",
    "02b868303d5aad30": "일본은행 단칸 대형 비제조업 업황 지수 2026년 6월 이후 최고치",
    "7e4a9864eba7be08": "일본은행 단칸 대형 제조업 업황 지수 1991년 5월 이후 최고치",
    "b0522947fd1b0e33": "일본 대형 제조업 단칸 지수 27 발표 예상치 26 이전치 24 상회",
    "7f2416b95a841336": "일본 대형 비제조업 단칸 지수 36 발표 예상치 35 이전치 35 상회",
    "b1a102506e02db02": "일본은행 단칸 12월 전 산업 업황판단지수 +11 유지",
    "45e929deb9b3595e": "일본 대기업 2026/27 회계연도 달러당 평균 환율 155.75엔 전망",
    "8e1495a6020710fe": "일본 전 기업 2026/27 회계연도 유로당 평균 환율 178.38엔 전망",
    "3140e41e0b2ad3df": "일본 중소기업 2026/27 회계연도 설비투자 3.6% 감소 전망",
    "194792701924db55": "일본 대기업 2026/27 회계연도 설비투자 11.4% 증가 전망",
    "4dcfdafb6685020d": "일본은행 단칸 12월 대기업 생산능력지수 -4로 하락",
    "e046311fe94ed16c": "일본 주요 제조업체 2026/27 회계연도 경상이익 22% 증가 전망",
    "523b95f8977fe9cf": "중국 인민은행 위안화 기준 환율 달러당 6.6842위안 고시 전망",
}
url = "https://cb1626e1.gaemigtp-main.pages.dev/news/macro/us?verify=wire-indicators-20261214"
request = urllib.request.Request(url, headers={
    "Cache-Control": "no-cache",
    "User-Agent": "gaemiGTP-public-news-verification/1.0",
})
with urllib.request.urlopen(request, timeout=20) as response:
    status = response.status
    data = json.loads(response.read())
if status != 200 or data.get("ok") is not True or not isinstance(data.get("items"), list):
    raise RuntimeError("public_macro_route_invalid")
rows = {str(row.get("id")): row for row in data["items"] if isinstance(row, dict)}
missing = sorted(set(EXPECTED) - set(rows))
if missing:
    raise RuntimeError("public_route_missing_target_ids:" + ",".join(missing))
mismatch = {
    row_id: {"expected": keyword, "actual": rows[row_id].get("headline_keyword")}
    for row_id, keyword in EXPECTED.items()
    if rows[row_id].get("headline_keyword") != keyword
}
print("PUBLIC_ROUTE_HTTP=" + str(status))
print("PUBLIC_ROUTE_ITEM_COUNT=" + str(len(data["items"])))
print("TARGET_COUNT=" + str(len(EXPECTED)))
print("PUBLIC_KEYWORD_MISMATCHES=" + json.dumps(mismatch, ensure_ascii=False))
if mismatch:
    raise RuntimeError("public_route_keyword_mismatch")
print("PUBLIC_SITE_KEYWORDS=VERIFIED")
