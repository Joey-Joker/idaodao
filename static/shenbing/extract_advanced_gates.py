"""Read original growth-system gates and Shenbing tooltip strings only."""
from pathlib import Path
import hashlib,json,mmap,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[2]/'server_build/out/tablebin_decomp.bin'
TERMS=(b'<GrowthOpenTable>',b'STR_SHEN_BING_JIA_ZI_ZHU_HUN',b'SHENBING_QLS',b'QlsFuhuo')
def main():
    out=[];strings=[];seen=set()
    with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
        for term in TERMS:
            pos=0
            while (pos:=data.find(term,pos))>=0:
                at=pos;pos+=len(term)
                lower=max(0,at-1024)
                line0=max(lower,data.rfind(b'\n',lower,at)+1)
                line1=data.find(b'\n',at,min(len(data),at+8192))
                if line1<0:line1=at+len(term)
                line=bytes(data[line0:line1])
                if term==TERMS[0] or b'<mItems 'in line:
                    strings.append({'term':term.decode(),'offset':at,'line':line.decode('utf-8','replace'),'line_sha256':hashlib.sha256(line).hexdigest()})
                if term!=TERMS[0]:continue
                start=max(data.rfind(b'<NewObj',max(0,at-4096),at),data.rfind(b'<[NewObj]',max(0,at-4096),at))
                if start<0 or start in seen:continue
                seen.add(start);close=b'</[NewObj]>' if data[start:start+2]==b'<[' else b'</NewObj>'
                end=data.find(close,pos,min(len(data),start+20_000_000))
                if end<0:raise ValueError('XML bounds')
                raw=bytes(data[start:end+len(close)]);name=f'growth_open_{start}.xml';(HERE/name).write_bytes(raw)
                text=re.sub(r'\s+\[[^\]]+\]="[^"]*"','',raw.decode('utf-8-sig').replace('[NewObj]','NewObj'))
                root=ET.fromstring(text);rows=[dict(tag=e.tag,attributes=dict(e.attrib))for e in root.find('GrowthOpenTable').iter()if e.attrib and 'IsStaticArray'not in e.attrib]
                out.append(dict(offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=name,rows=rows))
    result={'tables':out,'strings':strings};(HERE/'advanced_gate_resources.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False))
if __name__=='__main__':main()
