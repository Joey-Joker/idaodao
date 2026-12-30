from pathlib import Path
import mmap,re,json
p=Path('D:/天涯明月刀/analysis/server_build/out/tablebin_decomp.bin')
rows=[];seen=set()
with p.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as m:
    for term in (b'POTION',b'potion',b'JinChuang',b'jinchuang'):
        at=0
        while (at:=m.find(term,at))>=0:
            start=max(0,at-160);window=m[start:at+160]
            for hit in re.finditer(rb'\b(\w*(?:ID|Id|id))="(\d+)"\s+\1Name="([^"\r\n]*(?:POTION|potion|JinChuang|jinchuang)[^"\r\n]*)"',window):
                ident=int(hit[2]); name=hit[3].decode('utf8','replace')
                if ident in seen:continue
                seen.add(ident)
                rows.append(dict(id=ident,name=name,domain='buff' if name.startswith('BUFF_') else 'item_reference',source_offset=hex(start+hit.start())))
            at+=len(term)
out=Path(__file__).with_name('medicine_item_references.json')
out.write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(rows,ensure_ascii=False,indent=2))
