"""Cancel this task's single slow pure-reader process, with exact identity."""
import json
from pathlib import Path
import offline_prototype as owned
EXPECTED=dict(exe=str(Path('E:/Python315/python.exe').resolve()),created=134379259923001580)
handle=owned.open_process(0x101001,False,59036)
if not handle:raise RuntimeError('Observer already ended or unavailable')
try:
    if owned.wait(handle,0)==0:raise RuntimeError('Observer already ended')
    if owned.identity(handle)!=EXPECTED:raise RuntimeError('Observer process identity changed; refusing cancellation')
    owned.checked(owned.terminate(handle,0))
finally:owned.close(handle)
path=Path(__file__).resolve().parent/'static/dungeons/drop_rules/runtime_20261031_211312_3520bc/cancelled.json'
path.write_text(json.dumps(dict(cancelled=True,reason='Repeated per-row virtual memory queries were too slow; no snapshot accepted',observer_pid=59036,observer_created=EXPECTED['created']),indent=2),encoding='utf-8')
