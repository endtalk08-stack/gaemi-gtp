#!/usr/bin/env python3
"""Read-only: print the R2 uploader source (to see how requests are signed)."""
import inspect, sys
sys.path.insert(0, "/opt/gaemigtp-news/app")
from backend.services import r2_news_uploader as u
for line in inspect.getsource(u).splitlines():
    print("SRC| " + line)
