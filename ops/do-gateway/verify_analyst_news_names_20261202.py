"""Read-only post-deploy verification for analyst-news Korean company names."""
import os
import sys
import unittest

APP = "/opt/gaemigtp-news/app"
sys.path.insert(0, APP)
sys.path.insert(0, os.path.join(APP, "tests"))

from test_us_analyst_news import AnalystTest

suite = unittest.defaultTestLoader.loadTestsFromTestCase(AnalystTest)
result = unittest.TextTestRunner(verbosity=2).run(suite)
sys.exit(0 if result.wasSuccessful() else 1)
