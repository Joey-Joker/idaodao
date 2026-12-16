from pathlib import Path
import hashlib,json,mmap,re,sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
sys.path.insert(0,str(HERE.parent/'dungeons'))
from extract_single_longshoushan import xml

def tree(node):
    return dict(tag=node.tag,attributes=dict(node.attrib),children=[tree(c) for c in node])

def params(node):
    return [dict(c.attrib) for c in node.findall('vecParams/vecParams')]

def main():
    source=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
    records=[]
    with source.open('rb') as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ) as data:
        for aid in (10112321,10112322):
            needle=f'<m_vecFightAI iId="{aid}"'.encode()
            start=data.find(needle)
            if start<0:raise ValueError('Missing original Yanwu AI '+str(aid))
            closing=b'</m_vecFightAI>'
            end=data.find(closing,start,start+2000000)
            if end<0:raise ValueError('Incomplete original Yanwu AI '+str(aid))
            raw=data[start:end+len(closing)]
            file=f'mode_ai_{aid}.xml'
            (HERE/file).write_bytes(raw)
            root=xml(raw)
            groups=[]
            for node in root.iter():
                if node.tag not in ('astStates','vecParallelGroups','vecMutualExclusiveGroups') or 'iId' not in node.attrib:continue
                groups.append(dict(kind=node.tag,attributes=dict(node.attrib),
                    conditions=[dict(attributes=dict(c.attrib),params=params(c),floats=[dict(p.attrib) for p in c.findall('vecFloatParams/vecFloatParams')]) for c in node.findall('stCondSet/vecGroups/vecGroups/vecItems/vecItems')],
                    actions=[dict(attributes=dict(a.attrib),params=params(a),target=tree(a.find('stTarget'))) for a in node.findall('vecItems/vecItems')]))
            records.append(dict(kind='fighting_ai',id=aid,source=str(source),offset=start,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=file,tree=tree(root),groups=groups))
        for name,needle,tag in [('event',b'<m_Items EventID="410220"',b'm_Items'),('plane',b'<m_Planes dwPlaneId="410220"',b'm_Planes'),('condition',b'<m_Items ID="24035"',b'm_Items'),('chat_16891',b'<m_vecChat iID="16891"',b'm_vecChat')]:
            start=data.find(needle)
            if start<0:raise ValueError('Missing original '+name)
            raw=re.match(rb'<'+tag+rb'(?:[^>"]|"[^"]*")*>',data[start:start+65536])[0]
            if not raw.endswith(b'/>'):
                closing=b'</'+tag+b'>'
                end=data.find(closing,start,start+65536)
                if end<0:raise ValueError('Missing original closing '+name)
                raw=data[start:end+len(closing)]
            file=f'mode_{name}.xml';(HERE/file).write_bytes(raw)
            records.append(dict(kind=name,source=str(source),offset=start,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),file=file,tree=tree(xml(raw))))
    doc=dict(schema='tianya-original-yanwu-mode-evidence',records=records,
        limitations=['AI action/condition numeric semantics are retained literally unless independently established.','Client Lua presentation and generic map registration do not recover the authoritative server mode transition graph.'])
    (HERE/'mode_resources.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    for row in records:
        print(json.dumps({k:v for k,v in row.items() if k not in ('tree','groups')},ensure_ascii=False))
        if 'groups' in row:print(json.dumps(row['groups'],ensure_ascii=False))

if __name__=='__main__':main()
