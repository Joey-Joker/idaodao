from pathlib import Path
import hashlib,json,re,sys,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
sys.path.insert(0,str(HERE.parents[2]))
import literal_skill_books as books

def main():
    m=books.material();book=m['books'][2460110];skill=m['rows'][20182907]
    if book['learns']!=[20182907]:raise ValueError('Original White Egret book changed')
    actions=[o for f in skill['functions']['LogicFunc']['frames']for o in f['operations']]
    values=[a['value']for a in actions[0]['arguments']]
    if len(actions)!=1 or actions[0]['operation_name']!='RespawnMonsterByTarget'or len(values)!=21 or values[1]!='20186031':
        raise ValueError('Original fixed White Egret summon changed')
    source=ROOT/'analysis/server_build/out/tablebin_decomp.bin';start=1605862460-131072
    with source.open('rb')as f:f.seek(start);window=f.read(262144)
    at=window.index(b'<mNpcProperty dwNpcID="20186031"');end=window.index(b'</mNpcProperty>',at)+len(b'</mNpcProperty>');raw=window[at:end]
    root=ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',raw))
    target=HERE/'white_egret_npc_20186031.original.xml'
    with target.open('xb')as f:f.write(raw)
    functions={fn.tag:[dict(name=a.attrib['mName'],params=[p.attrib for p in a.iter('mParams')if'mName'in p.attrib])
        for a in fn.iter('mAction')if'mName'in a.attrib]for fn in root}
    result=dict(schema='original-white-egret-fixed-book-npc-source-v1',source=str(source.relative_to(ROOT)),source_size=source.stat().st_size,
        window=dict(offset=start,length=len(window),sha256=hashlib.sha256(window).hexdigest(),anchor_npc=20186052,anchor_offset=1605862460),
        book=book,skill={k:skill[k]for k in('id','behaviorID','words','raw_sha256','functions')},
        npc=dict(id=20186031,source_offset=start+at,source_length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
            path=str(target.relative_to(ROOT)),attributes=root.attrib,functions=functions),
        source_hashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()for p in(books.CAPTURE,target)},
        boundary='Source-only fixed family; no RPM, runtime, native execution, production edits or interpretation of unnamed Respawn21 units.')
    p=HERE/'white_egret_source_20261112.json'
    with p.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(result['npc'],ensure_ascii=False))

if __name__=='__main__':main()
