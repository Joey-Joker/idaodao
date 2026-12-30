"""Bounded original PET table extraction, no process access."""
import sys,mmap,json,hashlib,re
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'feature_resources'))
from extract_tables import extract_at,SOURCE
def main():
    rows=[];seen=set()
    with SOURCE.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as mm:
        for term in (b'PetComm',b'PetConfig',b'PetCfg',b'MaxPet',b'PET_MAX',b'PetCountMax',b'PetBagMax'):
            pos=0;count=0
            while (hit:=mm.find(term,pos))>=0:
                pos=hit+len(term);count+=1
                if count>15:break
                try:start,raw=extract_at(mm,hit)
                except ValueError:continue
                if start in seen:continue
                seen.add(start);path=HERE/f'hunting_pet_table_{start}.xml';path.write_bytes(raw)
                rows.append(dict(term=term.decode(),offset=start,size=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=str(path),prefix=raw[:220].decode('utf8','replace')))
    (HERE/'hunting_pet_extra_sources.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(rows,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
