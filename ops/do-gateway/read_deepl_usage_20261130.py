"""Read-only: DeepL monthly usage and the macro job's daily translated characters."""
import json, os, re, sys, urllib.request
sys.path.insert(0, "/opt/gaemigtp-news/app")
for l in open("/var/lib/gaemigtp-news/translate.env"):
    m = re.match(r"^(DEEPL_API_KEY)=(.*)$", l.strip())
    if m: os.environ[m.group(1)] = m.group(2).strip()
key = os.environ["DEEPL_API_KEY"]
host = "api-free.deepl.com" if key.endswith(":fx") else "api.deepl.com"
req = urllib.request.Request("https://%s/v2/usage" % host, headers={"Authorization": "DeepL-Auth-Key " + key})
print("USAGE", json.load(urllib.request.urlopen(req, timeout=20)))
st = json.load(open("/var/lib/gaemigtp-news/us-macro-news-state.json"))
print("MACRO_BUDGET", st.get("translate_budget"))
