"""Extract audited constant-return Lua configuration from passive snapshots."""
import hashlib,json,sys
from pathlib import Path
path=Path(sys.argv[1]);output=Path(__file__).resolve().parent/'lua_config.json'
values={};evidence={};potential=[]
for line in path.read_text('utf-8').splitlines():
    message=json.loads(line);data=message.get('payload',{})
    if data.get('kind')=='xinfa_potential_cache_rows':potential=data['rows']
    if data.get('kind')!='xinfa_lua_config_function':continue
    code=data.get('proto',{}).get('instructions',[]);up=data.get('upvalues',[])
    # Stock Lua5.1 GETUPVAL A0 B0; RETURN A0 B2; trailing RETURN A0 B1.
    if code==[4,16777246,8388638] and len(up)==1 and up[0]['index']==0:
        item=up[0]['value']
        if item['tag'] in (1,3,4):values[data['name']]=item['value'];evidence[data['name']]=data
if values.get('GetTengxinConditionLevel')!=150 or values.get('GetTengxinConditionQuestId')!=61951:
    raise ValueError('Original gate functions missing or changed; inspect new evidence')
result={'source':str(path),'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
        'values':values,'constant_return_evidence':evidence,
        'quest_finished_state':4,'quest_state_evidence':'native3018046..3018069 requires2443D00 result4',
        'potential_cache_count':len(potential)}
output.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'output':str(output),'values':values,'potential_cache_count':len(potential)},ensure_ascii=False))
