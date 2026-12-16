from pathlib import Path
import hashlib,json,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
SOURCE=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
ANCHOR=1605862460

def main():
    start=ANCHOR-131072
    with SOURCE.open('rb')as f:f.seek(start);window=f.read(262144)
    needle=b'<mNpcProperty dwNpcID="20186049"'
    at=window.index(needle);end=window.index(b'</mNpcProperty>',at)+len(b'</mNpcProperty>');raw=window[at:end]
    root=ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',raw))
    if root.attrib['dwNpcID']!='20186049':raise ValueError('Original Starlight NPC identity changed')
    target=HERE/'starlight_npc_20186049.original.xml'
    with target.open('xb')as f:f.write(raw)
    functions={}
    for fn in root:
        actions=[dict(name=a.attrib['mName'],params=[p.attrib for p in a.iter('mParams')if'mName'in p.attrib])for a in fn.iter('mAction')if'mName'in a.attrib]
        functions[fn.tag]=actions
    result=dict(schema='original-starlight-npc20186049-source-v1',source=str(SOURCE.relative_to(ROOT)),source_size=SOURCE.stat().st_size,
        bounded_window=dict(offset=start,length=len(window),sha256=hashlib.sha256(window).hexdigest(),anchor_npc=20186052,anchor_offset=ANCHOR),
        row=dict(id=20186049,source_offset=start+at,source_length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),
            path=str(target.relative_to(ROOT)),attributes=root.attrib,functions=functions),
        boundary='Original XML only; no actor spawn coordinates, Respawn21arg units or entity TTL inferred.')
    p=HERE/'starlight_npc_birth_20261112.json'
    with p.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    print(json.dumps(result,ensure_ascii=False))

if __name__=='__main__':main()
