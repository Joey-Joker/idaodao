"""Repeat the established offline regression folders; no client operations."""
from pathlib import Path
import json,re,subprocess,sys,time

root=Path(__file__).resolve().parents[2]
baseline=json.loads((root/'static/dungeons/offline_regression_latest.json').read_text(encoding='utf8'))
started=time.monotonic();rows=[];total=0
for old in baseline['results']:
    folder=old['folder'].replace('\\','/')
    result=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(root/folder),'-p','test_*.py','-q'],capture_output=True,text=True,encoding='utf8',errors='replace')
    output=result.stdout+result.stderr
    count=re.search(r'Ran (\d+) tests?',output)
    count=int(count.group(1)) if count else 0
    total+=count
    rows.append(dict(folder=folder,returncode=result.returncode,count=count,output=output))
    print(f'{folder}: {count} tests, exit {result.returncode}',flush=True)
record=dict(seconds=time.monotonic()-started,total=total,passed=all(r['returncode']==0 for r in rows),results=rows)
(Path(__file__).with_name('tracking_regression_latest.json')).write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({k:v for k,v in record.items() if k!='results'}),flush=True)
sys.exit(0 if record['passed'] else 1)
