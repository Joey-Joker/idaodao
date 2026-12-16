from pathlib import Path
import hashlib
import json
import sys
import time
import unittest

sys.dont_write_bytecode = True
WORK = Path(__file__).resolve().parent
CORE = Path('D:/天涯明月刀/analysis/codex_takeover')
SOURCE = WORK / 'dismount1108002_review/test_native_mount_cancel.py'
names = ['native_common_skills.py','native_entry_skills.py','native_jump_request.py',
         'native_gameplay.py','native_entry_runtime.py','native_entry_world.py','native_mount_flight.py',
         'native_dungeon_runtime.py','fashion_weather_skills.py','weather_skill_text_compile.py']
before = {n: hashlib.sha256((CORE / n).read_bytes()).hexdigest() for n in names}
source = SOURCE.read_text(encoding='utf-8')
assert source.count("STAGED=OUT/'staged'") == 1
namespace = dict(__file__=str(SOURCE), __name__='current_production_mount_tests')
exec(compile(source.replace("STAGED=OUT/'staged'", 'STAGED=CORE'), str(SOURCE), 'exec'), namespace)
suite = unittest.defaultTestLoader.loadTestsFromTestCase(namespace['MountCancelTests'])
started = time.monotonic()
with (WORK / 'current_production_mount_tests.log').open('w',encoding='utf-8',buffering=1) as output:
    result = unittest.TextTestRunner(stream=output,verbosity=2).run(suite)
after = {n: hashlib.sha256((CORE / n).read_bytes()).hexdigest() for n in names}
report = dict(tests=result.testsRun, failures=len(result.failures),errors=len(result.errors),
    seconds=time.monotonic()-started, before=before,after=after,source_stable=before==after,
    production_loaded=True,game_started=False)
(WORK / 'current_production_mount_tests.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps({k:v for k,v in report.items() if k not in ('before','after')}))
if not result.wasSuccessful() or before != after:
    print((WORK/'current_production_mount_tests.log').read_text(encoding='utf-8')[-6500:])
    sys.exit(1)
