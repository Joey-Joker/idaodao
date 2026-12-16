"""Bounded text evidence for QLS; descriptions are evidence, not formulas."""
from pathlib import Path
import hashlib,json,mmap
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
TERMS=('神王','SHENBING_QLS','QlsFuhuo','202207021')

def main():
    rows=[]
    with SOURCE.open('rb')as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ)as data:
        for term in TERMS:
            needle=term.encode();position=0
            for _ in range(64):
                position=data.find(needle,position)
                if position<0:break
                start=max(0,position-300);end=min(len(data),position+1200)
                raw=bytes(data[start:end]);rows.append(dict(term=term,offset=position,context_offset=start,
                    text=raw.decode('utf8','replace'),sha256=hashlib.sha256(raw).hexdigest()))
                position+=len(needle)
    path=HERE/'advanced_effect_qls_search.json'
    path.write_text(json.dumps(dict(source=str(SOURCE),source_bytes=SOURCE.stat().st_size,
        scope='first64 literal hits per fixed term,1500B maximum context',rows=rows),ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(path=str(path),counts={t:sum(r['term']==t for r in rows)for t in TERMS})))

if __name__=='__main__':main()
