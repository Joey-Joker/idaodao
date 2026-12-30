"""Bounded exact Wenxin table extraction from retained static TableBin dump."""
from pathlib import Path
import hashlib,json,mmap,re,sys,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1];sys.path.insert(0,str(CORE))
from static.feature_resources.extract_tables import extract_at
NAMES=('WenxinCommTable','WenxinSpellMergeTable','WenxinWenmaiGongmingTable','WenxinWenmaiTable',
       'WenxinXilianItemTable','WenxinXilianTable','WenxinXilianTejiTable','WenxinXinjingTable')


def build():
    refs=[];path=CORE.parents[1]/'analysis/server_build/out/tablebin_decomp.bin'
    with path.open('rb')as stream,mmap.mmap(stream.fileno(),0,access=mmap.ACCESS_READ)as data:
        for name in NAMES:
            at=data.find(('<'+name+'>').encode())
            if at<0:raise ValueError('Exact original Wenxin table missing '+name)
            start,raw=extract_at(data,at)
            if len(raw)>2000000:raise ValueError('Wenxin table extraction bound')
            root=ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',raw))
            # Exact row attributes, exclude serialized-object/type headers.
            rows=[dict(n.attrib)for n in root.iter()if n.tag=='m_Items'and len(set(n.attrib)-{'IsStaticArray','ArrayCount','XlsProp'})>1]
            (HERE/(name+'.xml')).write_bytes(raw)
            (HERE/(name+'_rows.json')).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf8')
            refs.append(dict(name=name,source='analysis/server_build/out/tablebin_decomp.bin',offset=start,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),rows=len(rows)))
    (HERE/'wenxin_sources.json').write_text(json.dumps(refs,ensure_ascii=False,indent=2),encoding='utf8')
    return refs


if __name__=='__main__':print(json.dumps(build(),ensure_ascii=False,indent=2))
