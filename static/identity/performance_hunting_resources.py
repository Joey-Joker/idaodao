"""Extract bounded original named performance/hunting tables from retained stream."""
from pathlib import Path
import mmap,re,json,hashlib,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parents[3]/'analysis/server_build/out/tablebin_decomp.bin'
def main():
    dest=HERE/'performance_hunting_resources';dest.mkdir(exist_ok=True)
    names=re.compile('AchvReq|Atlas|Music|Instrument|WenShi|Wenshi|YueLing|Literat|Artist|Creation|Painting|Calligraphy|Hunting|Animal|Trap|Poem|Quiz|CopyBook|YaJi|Yaji|WenTu|ShuHua|DrawPicture|ArtTable|CreateBook')
    out=[]
    with SOURCE.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
        for match in re.finditer(rb'<\[?NewObj\]?\s+ObjName="([^"]+)"[^>]*>',data):
            name=match[1].decode('utf8','replace');child=re.match(rb'\s*<([A-Za-z_][A-Za-z_0-9]*)',data[match.end():match.end()+200]);tag=child[1].decode() if child else ''
            if not names.search(name+' '+tag):continue
            if any(x in name for x in ('NPCAvatar','Player','AudioRes','GrowUpRecommend','NpcAI','PlaneMusicBoss')):continue
            end=data.find(b'</NewObj>',match.end(),min(len(data),match.end()+12000000))
            if end<0:continue
            raw=data[match.start():end+9];fn=re.sub(r'[^\w.-]','_',name if name!='None' else tag)+'_'+str(match.start())+'.xml'
            (dest/fn).write_bytes(raw)
            entry={'name':name,'tag':tag,'offset':match.start(),'bytes':len(raw),'file':fn,'sha256':hashlib.sha256(raw).hexdigest()}
            try:
                root=ET.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw));fields={};count={}
                for element in root.iter():
                    if 'IsStaticArray' in element.attrib:continue
                    fields.setdefault(element.tag,set()).update(element.attrib);count[element.tag]=count.get(element.tag,0)+1
                entry.update(fields={k:sorted(v) for k,v in fields.items()},counts=count)
            except ET.ParseError as error:entry['parse_error']=str(error)
            out.append(entry)
    (HERE/'performance_hunting_resources.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf8')
    print('\n'.join(str((r['offset'],r['name'],r['tag'],r.get('counts'))) for r in out))
if __name__=='__main__':main()
