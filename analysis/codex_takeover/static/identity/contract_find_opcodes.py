"""Pure retained name-switch evaluation; no native code execution."""
from pathlib import Path
import sys,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'ling_jingwei'));from map_names import name
rows=[];errors=[]
for mid in range(1,0x9000):
    try:label=name(mid)
    except Exception as e:errors.append((mid,str(e)));continue
    if label and any(k in label.upper()for k in ('DART','ARREST','ASSASS','BOUNTY')):
        rows.append(dict(mid=mid,opcode=hex(mid),name=label))
(HERE/'contract_opcode_inventory.json').write_text(json.dumps({'rows':rows,'errors':errors},indent=2),encoding='utf8')
print(json.dumps(rows,indent=2));print('errors',len(errors))
