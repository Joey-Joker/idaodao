"""Initial original fishing resource/name/native-string inventory, no runtime."""
from pathlib import Path
import hashlib,json,re,struct,sys
import xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native
def main():
    strings=[];data=native.EXE_PATH.read_bytes()
    for m in re.finditer(rb'[A-Za-z_][A-Za-z_0-9.:/]{3,}',data):
        text=m.group().decode('ascii')
        if any(t in text.lower() for t in ('fish','fising','diaoyu','diao_yu')):
            strings.append({'name':text,'va':hex(native.IB+native.PE.get_rva_from_offset(m.start()))})
    tables=[]
    for path in sorted((HERE/'resource_tables').glob('*Fish*xml')):
        raw=path.read_bytes();clean=re.sub(rb'\s+\[XlsProp\]="[^"]*"',b'',raw)
        root=ET.fromstring(clean);rows=[dict(e.attrib) for e in root.iter() if e.attrib and any(k in e.attrib for k in ('nFishId','nFishGroupId','nItemId','nId','nBiteDelaySec'))]
        tables.append({'path':str(path),'sha256':hashlib.sha256(raw).hexdigest(),'object':root.attrib.get('ObjName'),'rows':len(rows),'sample':rows[:2]})
    targets={int(r['va'],16):r['name'] for r in strings if 'MSGID_FISH_' in r['name'] or 'GetFishingStartSkillId' in r['name'] or 'CanStartSingleFishing' in r['name']}
    references=[]
    for region in native.MAP['regions']:
        code=native.DUMP[region['off']:region['off']+region['size']]
        for m in re.finditer(rb'[\x48\x4c][\x8d\x8b][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]',code):
            va=region['va']+m.start();target=va+7+struct.unpack_from('<i',code,m.start()+3)[0]
            if target in targets:references.append({'instruction':hex(va),'target':hex(target),'name':targets[target]})
    report={'strings':strings,'resources':tables,'references':references}
    (HERE/'fishing_discovery.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print('matching native strings',len(strings))
    print('\n'.join(r['va']+' '+r['name'] for r in strings if 'MSG' in r['name'] or 'req' in r['name'].lower() or 'rsp' in r['name'].lower() or 'ntf' in r['name'].lower() or 'start' in r['name'].lower() or 'stop' in r['name'].lower()))
    print('references',json.dumps(references,ensure_ascii=False,indent=2))
    print('resource counts',[(r['object'],r['rows']) for r in tables])
if __name__=='__main__':main()
