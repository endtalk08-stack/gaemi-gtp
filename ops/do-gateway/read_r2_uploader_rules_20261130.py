"""Read-only: show which R2 object keys the deployed news uploader accepts."""
import glob, re
for path in glob.glob("/opt/**/r2_news_uploader.py", recursive=True) + glob.glob("/srv/**/r2_news_uploader.py", recursive=True) + glob.glob("/home/**/r2_news_uploader.py", recursive=True):
    print("FILE", path)
    for n, line in enumerate(open(path), 1):
        if re.search(r"news/|ALLOW|allow|KEYS|object_key|startswith|fullmatch|match\(", line):
            print("%4d %s" % (n, line.rstrip()[:160]))
