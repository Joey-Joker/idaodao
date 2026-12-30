"""Only retained resource/static-source examination; no game access."""
from pathlib import Path
import json,mmap,re
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]

def main():
    source=ROOT/'analysis/server_build/out/tablebin_decomp.bin';hits=[]
    with source.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        for sid in (17104001,17104101,17104301,17106001,17106501):
            term=b'"'+str(sid).encode()+b'"';pos=0;found=0
            while (off:=mm.find(term,pos))>=0:
                pos=off+len(term);found+=1
                if found>32:break
                start=mm.rfind(b'<',max(0,off-1500),off)
                end=mm.find(b'>',off,min(len(mm),off+6000))
                hits.append({'skill':sid,'offset':off,'tag_start':start,'context':mm[max(start,off-600):min(end+1,off+2000)].decode('utf-8','replace')})
    (HERE/'wudu_geometry_original_xml_hits.json').write_text(json.dumps({'source':str(source),'hits':hits},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(hits,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
