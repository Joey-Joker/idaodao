from pathlib import Path
import json,mmap
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
def main():
    out=[]
    with (ROOT/'analysis/server_build/out/tablebin_decomp.bin').open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
        start=0
        while (at:=data.find(b'CampPresRelation',start))>=0:
            a=max(data.rfind(b'<NewObj',max(0,at-1024),at),data.rfind(b'<[NewObj]',max(0,at-1024),at))
            if a>=0:
                ends=[(data.find(term,at,at+1024*1024),len(term)) for term in (b'</NewObj>',b'</[NewObj]>')]
                ends=[(e,length) for e,length in ends if e>=0]
                if ends:
                    e,length=min(ends);end=e+length;raw=data[a:end]
                    file=HERE/('CampPresRelation_'+str(a)+'.xml');file.write_bytes(raw)
                    if not any(r['offset']==a for r in out):out.append(dict(offset=a,length=len(raw),file=file.name,head=raw[:700].decode('utf-8','replace')))
            start=at+15
    (HERE/'camp_relation_locations.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(out,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
