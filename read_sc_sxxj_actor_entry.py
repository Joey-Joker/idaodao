"""One dependency explicitly named in recovered sc_sxxj layout, verified child RPM only."""
from pathlib import Path
import hashlib,json,types
import read_pendant_sidecar_vfs as original
import read_entry_buff_conditions as owned
import offline_prototype as runtime
HERE=Path(__file__).resolve().parent;OUT=HERE/'static/mall/fashion_resources'
def main():
    records=[]
    for path in runtime.RUNS.glob('*.json'):
        rec=json.loads(path.read_bytes())
        if rec.get('state')!='running':continue
        try:owned.validate_record(rec,rec['token'],runtime.EXE,runtime.EXPECTED_EXE)
        except ValueError:continue
        h=runtime.owned_handle(rec['game'])
        if h:records.append(rec);runtime.close(h)
    if len(records)!=1:raise ValueError('Exactly one true owned running session required')
    children=[r for r in json.loads(original.IDENTITY.read_text(encoding='utf-8-sig'))if r['parent_pid']==records[0]['game']['pid']]
    if len(children)!=1:raise ValueError('Exact official sidecar child required')
    capture=types.FunctionType(original.capture.__code__,dict(original.capture.__globals__,NAMES=('Data\\archetype\\Root\\Actor\\ShuXiuXiaoJing_ManZhang.xml',)))
    sources=[Path(__file__),Path(original.__file__),original.IDENTITY,OUT/'sc_sxxj_original_20261112.xml',HERE/'read_entry_buff_conditions.py',HERE/'read_tiger_tail_skill_conditions.py',HERE/'offline_prototype.py']
    runner=types.FunctionType(owned.run.__code__,dict(owned.run.__globals__,load_request=lambda:dict(child=children[0],game=records[0]['game']),source_hashes=lambda req:{str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in sources},capture=capture))
    result=runner(records[0]['token']);path=OUT/(records[0]['token']+'_sc_sxxj_actor_entry.json')
    with path.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(dict(path=str(path),capture_complete=result['capture_complete'],bytes=result['conditions']['sidecar_bytes'],hits=[(m['container_raw'],x['entry'])for i in result['conditions']['interfaces']for m in i['mounts']for x in m['lookups']if x['entry']])))
if __name__=='__main__':main()
