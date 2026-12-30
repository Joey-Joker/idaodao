"""Local read-only lookup of God16 payload provenance;never attaches a process."""
from pathlib import Path
import hashlib,json,mmap
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
SOURCE=ROOT.parent/'server_build/out/tablebin_decomp.bin'
TERMS=('2500600','2500601','2500700','2500800','攻心诀','GongXin','Gongxin')
def main():
    rows=[]
    with SOURCE.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as data:
        for term in TERMS:
            needle=term.encode();position=0
            for _ in range(48):
                position=data.find(needle,position)
                if position<0:break
                start=max(0,position-300);raw=bytes(data[start:min(len(data),position+900)])
                rows.append(dict(term=term,offset=position,context_offset=start,
                    text=raw.decode('utf8','replace'),sha256=hashlib.sha256(raw).hexdigest()))
                position+=len(needle)
    result=dict(source=str(SOURCE),source_bytes=SOURCE.stat().st_size,
        policy='First48 fixed-term literal hits,max1200B context,read-only mmap;not runtime or formulas',rows=rows)
    dest=HERE/'advanced_effect_gongxin_search.json'
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(path=str(dest),counts={t:sum(r['term']==t for r in rows)for t in TERMS})))
if __name__=='__main__':main()
