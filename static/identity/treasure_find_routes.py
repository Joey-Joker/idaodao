from pathlib import Path
import sys,inspect,json
H=Path(__file__).resolve().parent;sys.path.insert(0,str(H.parent/'ling_jingwei'));import map_names as names
ns=vars(names).copy();exec(inspect.getsource(names.name).replace('range(100)','range(2000)'),ns)
out=[]
for mid in [0x47e1,0x47e2,0x47e3,0x47e4,0x47e5,0x47e6,0x47e7,0x47fc,0x4807,0x4808]:
 try:value=ns['name'](mid,pc=0x3999a90,route=True);out.append({'mid':mid,'function':hex(value or 0)})
 except Exception as e:out.append({'mid':mid,'error':str(e)})
(H/'treasure_routes.json').write_text(json.dumps(out,indent=2),encoding='utf8');print(out)
