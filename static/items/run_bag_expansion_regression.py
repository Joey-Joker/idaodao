"""Bounded temporary-store regression, with complete per-group local logs."""
from pathlib import Path
import datetime,hashlib,json,re,subprocess,sys,time

HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
GROUPS=[('static/items','test_*bag*.py'),('static','test_native_purchase_store.py'),
    ('static','test_native_mall.py'),('static','test_native_inventory_store.py'),
    ('static','test_gm_tool.py'),('static','test_native_cultivation.py'),
    ('static','test_cultivation_items.py'),('static','test_cultivation_state.py'),
    ('static','test_native_equipment.py'),('static','test_lingshi_inventory.py'),
    ('static','test_native_travel.py'),('static','test_longzhu_state_migration.py'),
    ('static','test_shenbing_profile.py'),('static/ling_jingwei','test_*.py'),
    ('static/identity','test_identity_store.py'),('static/identity','test_identity_tool_uses.py'),
    ('static/identity','test_identity_fish_items.py'),
    ('static/identity','test_identity_performance_atlas_runtime.py'),
    ('static/identity','test_native_identity_atlas.py')]

def main():
    started=time.monotonic();stamp=datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    folder=HERE/('bag_regression_'+stamp);folder.mkdir()
    results=[]
    for number,(directory,pattern) in enumerate(GROUPS,1):
        command=[sys.executable,'-B','-m','unittest','discover','-s',directory,'-p',pattern,'-q']
        log=folder/(f'{number:02d}_'+pattern.replace('*','all')+'.log')
        try:
            proc=subprocess.run(command,cwd=CORE,capture_output=True,encoding='utf8',errors='replace',timeout=180)
            output=proc.stdout+proc.stderr;code=proc.returncode
        except subprocess.TimeoutExpired as exc:
            def text(x):return x.decode('utf8','replace') if type(x) is bytes else x or ''
            output=text(exc.stdout)+text(exc.stderr)+'\nTimed out after180seconds.\n';code=124
        log.write_text(output,encoding='utf8')
        match=re.search(r'Ran (\d+) tests?',output)
        failures=re.findall(r'^(?:FAIL|ERROR): (.+)$',output,re.M)
        result=dict(folder=directory,pattern=pattern,count=int(match.group(1)) if match else 0,
            returncode=code,failures=failures,log=str(log.resolve()),log_sha256=hashlib.sha256(log.read_bytes()).hexdigest())
        results.append(result)
        print(json.dumps(result,ensure_ascii=False),flush=True)
    doc=dict(schema='offline-bag-expansion-targeted-regression-v1',seconds=time.monotonic()-started,
        total=sum(r['count'] for r in results),passed=all(r['returncode']==0 for r in results),
        no_game_operations=True,temporary_store_tests=True,results=results)
    target=HERE/'bag_expansion_regression_latest.json';target.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in doc.items() if k!='results'},ensure_ascii=False),flush=True)
    return 0 if doc['passed'] else 1

if __name__=='__main__':raise SystemExit(main())
