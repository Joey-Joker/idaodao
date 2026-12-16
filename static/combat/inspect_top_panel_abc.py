from pathlib import Path
import json,sys
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent/'mall'))
from dis_gfx_abc import dis
path=HERE/'top_panel_UI_539626878.abc.json';d=json.loads(path.read_text(encoding='utf-8'))[0]['abc']
hits=[]
with (HERE/'top_panel_abc_selected.txt').open('w',encoding='utf-8') as fp:
    for body in d['bodies']:
        mid=body['method']
        try:code=dis(d,mid)
        except Exception as e:continue
        if any(term in code for term in ('mGongLiValue','mZhanLiValue','mGongLiTxt','mZhanLiTxt','OnPVEPowerDataChanged')) or mid in (509,516):
            m=d['methods'][mid];hits.append({'method':mid,'name':m['name'],'traits':m['traits']})
            fp.write('METHOD '+str(mid)+' '+str(m)+'\n'+code+'\n\n')
print(json.dumps(hits,ensure_ascii=False,indent=2))
