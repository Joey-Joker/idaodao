"""Narrow retained TableBin queries for original hunting skill/buff records."""
from pathlib import Path
import mmap,json
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
def main():
    rows=[]
    with SOURCE.open('rb')as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ)as data:
        for term in (b'"4022001"',b'"4022002"',b'"4022003"',b'"4022004"',b'"4022005"',b'"4022006"',b'"4022007"',b'"4022008"'):
            pos=0;count=0
            while (hit:=data.find(term,pos))>=0:
                pos=hit+len(term);count+=1
                if count>30:break
                start=data.rfind(b'<',max(0,hit-300),hit);end=data.find(b'>',hit,hit+1200)
                if start<0 or end<0:continue
                s=data[start:end+1].decode('utf8','replace')
                rows.append({'term':term.decode(),'offset':hit,'prefix':s})
    (HERE/'hunting_arrow_resource_hits.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(rows,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
