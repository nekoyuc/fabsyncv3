#!/usr/bin/env python3
"""Run Stage 1 and inherited isolated regressions, excluding live-project migration fixtures."""
from pathlib import Path
import json
import sys
import unittest
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root/'src'),str(root/'tests_v1'),str(root/'tests')]
loader=unittest.TestLoader()
suite=unittest.TestSuite()
for p in sorted((root/'tests').glob('test_*.py')):
    if p.name=='test_motion_work_funding.py':
        continue  # Requires an external Booth 6 snapshot; legacy maintenance isn't a v3 capability.
    suite.addTests(loader.loadTestsFromName(p.stem))
result=unittest.TextTestRunner(verbosity=1).run(suite)
(root/'validation').mkdir(exist_ok=True)
(root/'validation/backend-tests.json').write_text(json.dumps({'tests':result.testsRun,'passed':result.wasSuccessful(),
    'failures':[str(t) for t,_ in result.failures],'errors':[str(t) for t,_ in result.errors],
    'skipped':[{'test':str(t),'reason':reason} for t,reason in result.skipped],
    'excluded_module':'test_motion_work_funding: requires an external Booth 6 maintenance snapshot; not a v3 capability'},indent=2)+'\n')
raise SystemExit(not result.wasSuccessful())
