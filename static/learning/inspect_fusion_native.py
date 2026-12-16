"""Finite original string/xref discovery for native Wenxin fusion UI."""
from pathlib import Path
import json,re,sys
CORE=Path(__file__).resolve().parents[2];sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n
TERMS=['QSUIWenxinBlendPanel_OnBlendClick','QSUIWenxinBlendPanel_OnDecomposeClick',
    'QSUIWenxinBlendPanel_GetUIData','[stWenxin_spell_merge_req]','[stWenxin_spell_merge_rsp]',
    'CS_MSGID_WENXIN_SPELL_MERGE_REQ','CS_MSGID_WENXIN_SPELL_MERGE_RSP','bWenxin_spell_merge_status']

def main():
    raw=n.EXE_PATH.read_bytes();targets={};rows=[]
    for term in TERMS:
        vas=set();needle=term.encode()+b'\0';pos=0
        while(at:=raw.find(needle,pos))>=0:
            pos=at+1
            try:vas.add(n.IB+n.PE.get_rva_from_offset(at))
            except Exception:pass
        pos=0
        while(at:=n.DUMP.find(needle,pos))>=0:
            pos=at+1
            for r in n.MAP['regions']:
                if r['off']<=at<r['off']+r['size']:vas.add(r['va']+at-r['off'])
        for va in vas:targets[va]=term
        rows.append(dict(term=term,vas=[hex(v)for v in sorted(vas)],xrefs=[]))
    by={r['term']:r for r in rows}
    for r in n.MAP['regions']:
        data=n.DUMP[r['off']:r['off']+r['size']]
        for m in re.finditer(rb'[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d].{4}',data,re.S):
            va=r['va']+m.start();target=va+7+int.from_bytes(m.group()[3:],'little',signed=True)
            if target in targets:by[targets[target]]['xrefs'].append(hex(va))
    (CORE/'static/learning/fusion_native_xrefs.json').write_text(json.dumps(rows,indent=2),encoding='utf8')
    print(json.dumps(rows,indent=2))
if __name__=='__main__':main()
