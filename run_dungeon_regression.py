"""Run all existing static unittest folders in isolated Python processes."""
from pathlib import Path
import subprocess,sys,time,json
root=Path(__file__).resolve().parent
folders=sorted({p.parent for p in (root/'static').rglob('test_*.py')})
report=[];started=time.time()
for folder in folders:
    result=subprocess.run([sys.executable,'-B','-m','unittest','discover','-s',str(folder),'-p','test_*.py'],cwd=root,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace')
    report.append(dict(folder=str(folder.relative_to(root)),returncode=result.returncode,output=result.stdout))
    print(report[-1]['folder'],result.returncode,result.stdout[-450:],flush=True)
dest=root/'static/dungeons/offline_regression_latest.json'
dest.write_text(json.dumps(dict(seconds=time.time()-started,results=report),ensure_ascii=False,indent=2),encoding='utf8')
raise SystemExit(1 if any(r['returncode'] for r in report) else 0)
