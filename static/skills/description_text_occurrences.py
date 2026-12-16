from pathlib import Path
import json,mmap,re
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
TERMS=['云台三落','苍龙出水','驱影','饮血','m_kTipsFunction','TipsDecorative','SkillValue(','[CastGroup]','[NewSkillValue]']
out=[]
with (ROOT/'analysis/server_build/out/tablebin_decomp.bin').open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
    for term in TERMS:
        b=term.encode();hits=[];pos=0
        while len(hits)<80:
            p=mm.find(b,pos)
            if p<0:break
            pos=p+len(b)
            s=max(mm.rfind(t,max(0,p-1_000_000),p+1) for t in (b'<NewObj',b'<[NewObj]'))
            hits.append({'offset':p,'object_start':s,'object_head':mm[s:s+150].decode('utf-8','replace') if s>=0 else '', 'context':mm[max(0,p-240):p+950].decode('utf-8','replace')})
        out.append({'term':term,'hits':hits,'capped':len(hits)==80})
(HERE/'description_text_occurrences.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps([{'term':x['term'],'count':len(x['hits']),'capped':x['capped'],'heads':[y['object_head'][:100] for y in x['hits'][:12]]} for x in out],ensure_ascii=False,indent=2))
