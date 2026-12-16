"""Read-only bounded evidence from retained table stream and shipped SFC frames."""
from pathlib import Path
import json,mmap,re,struct,sys,hashlib
from compression import zstd
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(ROOT/'analysis/server_build/src'))
from sfc_unpack import scan_zstd_frames
TERMS=[b'SkillClientTable',b'TipsFunction',b'm_kTipsFunction',b'SKILLL_ZW_Shadow_Lv1',b'SKILLL_HS_',b'GetSkillTips',b'GetSkillDesc',b'SkillExplain',b'SkillDescription']

def main():
    doc={'scope':'Read-only shipped resource and retained stream scan; no process access','stream':[],'archives':[],'hits':[]}
    path=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
    with path.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        for term in TERMS:
            pos=0; hits=[]
            while len(hits)<30:
                p=mm.find(term,pos)
                if p<0:break
                pos=p+len(term)
                starts=[mm.rfind(t,max(0,p-8_000_000),p+1) for t in (b'<NewObj',b'<[NewObj]')]
                s=max(starts)
                head=mm[s:s+180].decode('utf-8','replace') if s>=0 else ''
                hits.append({'offset':p,'object_start':s,'object_head':head,'context':mm[max(0,p-100):p+300].decode('utf-8','replace')})
            doc['stream'].append({'term':term.decode(),'hits':hits,'capped':len(hits)==30})
    for rel in ('SFC/Common.sfc','data_org_dyn.sfc','data_org_dyn_base.sfc'):
        path=ROOT/rel;st={'path':rel,'good':0,'bad':0};doc['archives'].append(st)
        with path.open('rb') as f:
            for p in scan_zstd_frames(path):
                f.seek(p-4);n=struct.unpack('<I',f.read(4))[0]
                if not 0<n<=8*1024*1024:st['bad']+=1;continue
                try:data=zstd.ZstdDecompressor().decompress(f.read(n),max_length=128*1024*1024)
                except Exception:st['bad']+=1;continue
                st['good']+=1;hits=[t.decode() for t in TERMS if t in data]
                if not hits:continue
                filename=f'description_source_{path.stem}_{p}.bin'
                (HERE/filename).write_bytes(data)
                doc['hits'].append({'archive':rel,'frame_position':p,'decoded_bytes':len(data),'sha256':hashlib.sha256(data).hexdigest(),'file':filename,'terms':hits,'head':data[:160].decode('utf-8','replace')})
    out=HERE/'description_resource_probe.json';out.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'stream':[(r['term'],len(r['hits']),r['capped']) for r in doc['stream']],'archives':doc['archives'],'hits':doc['hits']},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
