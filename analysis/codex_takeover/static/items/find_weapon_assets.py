"""Bounded name search in the existing decompressed resource table, no extraction."""
import json,mmap
from pathlib import Path
root=Path(__file__).resolve().parents[3]
path=root/'server_build/out/tablebin_decomp.bin'
names=('Weapon_SW_M_Main_1001','Weapon_SW_M_Auxiliary_1001')
results=[]
with path.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
    for name in names:
        at=0;hits=[]
        while len(hits)<6:
            at=data.find(name.encode(),at)
            if at<0:break
            hits.append({'offset':at,'context':data[max(0,at-200):at+900].decode('utf-8',errors='replace')})
            at+=len(name)
        results.append({'name':name,'hits':hits})
print(json.dumps(results,ensure_ascii=False,indent=2))
Path(__file__).with_name('weapon_asset_table_hits.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
