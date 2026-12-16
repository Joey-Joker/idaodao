from pathlib import Path
import json,struct
HERE=Path(__file__).resolve().parent
src=HERE.parent/'feature_resources/runtime_20261029_141719/items.jsonl'
def walk(x,path):
    if isinstance(x,dict):
        if x.get('id')==16103001:
            out={'path':path,'row':x}
            if 'words' in x and len(x['words'])>51:
                out['direction_c8']=x['words'][50]
                out['offset_cc']=struct.unpack('<f',struct.pack('<I',x['words'][51]))[0]
            print(json.dumps(out,ensure_ascii=False))
        for k,v in x.items():
            if isinstance(v,(list,dict)):walk(v,path+'/'+k)
    elif isinstance(x,list):
        for i,v in enumerate(x):walk(v,path+'/'+str(i))
for n,line in enumerate(src.open(encoding='utf-8')):
    try:walk(json.loads(line),str(n+1))
    except json.JSONDecodeError:pass
