"""Single narrow literal-ID source inspection, not a general stream dump."""
import mmap,re,json,hashlib
from pathlib import Path
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[3]/'analysis/server_build/out/tablebin_decomp.bin'
WANTED=(530032,530033,530034,2210005,2210006,2210009,10520038)
def main():
    rows=[]
    with SOURCE.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as data:
        for tid in WANTED:
            token=f'="{tid}"'.encode();off=0;n=0
            while True:
                off=data.find(token,off)
                if off<0:break
                start=data.rfind(b'<',max(0,off-6000),off);end=data.find(b'>',off,min(len(data),off+10000))
                if start>=0 and end>=0:
                    raw=data[start:end+1]
                    if any(x in raw for x in(b'szName=',b'NormalItem',b'm_nItemID=')):
                        rows.append(dict(id=tid,offset=start,raw=raw.decode('utf8','replace'),sha256=hashlib.sha256(raw).hexdigest()));n+=1
                off+=len(token)
                if n>100:raise ValueError('hunting literal candidate bound')
    (HERE/'hunting_reward_source_literals.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
    for r in rows:print(r['id'],r['offset'],r['raw'][:1500])
if __name__=='__main__':main()
