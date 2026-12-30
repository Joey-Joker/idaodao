"""Narrow original ID/label literal provenance, no target process or saves."""
from pathlib import Path
import json,mmap,hashlib,re
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1]
SOURCE=ROOT.parents[1]/'analysis/server_build/out/tablebin_decomp.bin'
TERMS=(b'="2100103"',b'="10301022"',b'QS_MONEY_TIANKUIBI',b'MONEY_TIANKUIBI')
def main():
    hits=[]
    with SOURCE.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for term in TERMS:
            off=0;n=0
            while True:
                off=mm.find(term,off)
                if off<0:break
                n+=1
                if n>4000:raise ValueError('exact escort source hit bound')
                start=mm.rfind(b'<',max(0,off-65536),off);end=mm.find(b'>',off,min(len(mm),off+32768))
                if start>=0 and end>=0:
                    raw=mm[start:end+1]
                    # Keep row context, not an invented parsed numeric match.
                    context=mm[max(0,start-2500):min(len(mm),end+1800)]
                    frame=mm.rfind(b'<NewObj',max(0,start-32000000),start)
                    header=mm[frame:frame+200]if frame>=0 else b''
                    hits.append(dict(term=term.decode(),offset=start,literal_offset=off,raw=raw.decode('utf8','replace'),
                        raw_sha256=hashlib.sha256(raw).hexdigest(),context=context.decode('utf8','replace'),frame_offset=frame,frame_header=header.decode('utf8','replace')))
                off+=len(term)
    out=HERE/'escort_flag_source_literal_audit.json'
    out.write_text(json.dumps(dict(source=str(SOURCE),source_bytes=SOURCE.stat().st_size,hits=hits),ensure_ascii=False,indent=2),encoding='utf8')
    print('hits',len(hits))
    for h in hits:print(h['term'],h['offset'],h['raw'][:330].replace('\n',' '))
if __name__=='__main__':main()
