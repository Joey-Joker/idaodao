"""Extract exact original GameStringTable frame from retained local stream."""
from pathlib import Path
import sys,mmap,json,hashlib,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent/'feature_resources'))
from extract_tables import SOURCE,extract_at

def main():
    results=[];scanned=0
    with SOURCE.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for term in(b'<GameStringTable>',b'<[GameStringTable]>'):
            pos=0
            for _ in range(10000):
                hit=mm.find(term,pos)
                if hit<0:break
                pos=hit+len(term);scanned+=1
                closing=b'</GameStringTable>'if term==b'<GameStringTable>'else b'</[GameStringTable]>'
                end=mm.find(closing,hit,min(len(mm),hit+8*1024*1024))
                if end<0:raise ValueError('bounded original GameStringTable end')
                if b'9008'not in mm[hit:end]:continue
                off,raw=extract_at(mm,hit)
                dest=HERE/f'hunter_GameStringTable_{off}.xml';dest.write_bytes(raw)
                fixed=re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw)
                tree=ET.fromstring(fixed);matches=[]
                for node in tree.iter():
                    if '9008'in node.attrib.values():matches.append(dict(tag=node.tag,attributes=dict(node.attrib)))
                row=dict(source=str(SOURCE),offset=off,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=str(dest),matches=matches)
                results.append(row);print(json.dumps(row,ensure_ascii=False))
    (HERE/'hunter_message9008_sources.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf8')
    print('scanned_frames',scanned,'candidate_frames',len(results))
if __name__=='__main__':main()
