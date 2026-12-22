import json
from pathlib import Path
p=Path('/var/lib/gaemigtp-news/us-industry-featured-caps.json')
data=json.loads(p.read_text())
print('FEATURED_CAPS='+json.dumps({'day':data['day'],'caps':data['caps']},sort_keys=True))
