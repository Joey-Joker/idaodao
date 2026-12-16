"""Saved-artifact opcode/resource audit; no live process access."""
from pathlib import Path
import sys,json,re,mmap,hashlib,xml.etree.ElementTree as E
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from performance_hunting_discovery import names

def main():
    result={'opcodes':[],'resources':[]}
    for mid in range(1,0x9000):
        label=names.lookup(mid)
        if label and re.search(r'ASN|ASSASS|KILLER|XING_SHANG|XIA_SHANG|SHANG_GU|SHI_JING|TRADE|IDENTITY.*(CANCEL|RESET)',label):
            result['opcodes'].append(dict(mid=mid,opcode=hex(mid),name=label))
    source=HERE.parents[3]/'analysis/server_build/out/tablebin_decomp.bin'
    directory=HERE/'assassination_resources';directory.mkdir(exist_ok=True)
    with source.open('rb')as file,mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ)as data:
        for hit in re.finditer(rb'<\[?NewObj\]?\s+ObjName="([^"]+)"[^>]*>',data):
            name=hit[1].decode('utf8','replace')
            child=re.match(rb'\s*<([A-Za-z_][A-Za-z_0-9]*)',data[hit.end():hit.end()+200]);tag=child[1].decode()if child else''
            if not re.search(r'Assass|Assassin|Killer|ShangGu|Shanggu|XingShang|Xingshang|XiaShang|ShiJing|IdentityReset|TradeLimit|TradeQuota|Trader|TradeGoods',name+' '+tag,re.I):continue
            end=data.find(b'</NewObj>',hit.end(),min(len(data),hit.end()+12000000))
            if end<0:continue
            raw=data[hit.start():end+9];filename=re.sub(r'[^\w.-]','_',name if name!='None'else tag)+'_'+str(hit.start())+'.xml'
            (directory/filename).write_bytes(raw)
            row=dict(name=name,tag=tag,offset=hit.start(),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=filename)
            try:
                tree=E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw));fields={};counts={}
                for el in tree.iter():
                    if'IsStaticArray'in el.attrib:continue
                    fields.setdefault(el.tag,set()).update(el.attrib);counts[el.tag]=counts.get(el.tag,0)+1
                row.update(fields={k:sorted(v)for k,v in fields.items()},counts=counts)
            except E.ParseError as e:row['parse_error']=str(e)
            result['resources'].append(row)
    (HERE/'assassination_discovery.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(result['opcodes'],indent=2))
    print([(r['name'],r['tag'],r['bytes'])for r in result['resources']])

if __name__=='__main__':main()
