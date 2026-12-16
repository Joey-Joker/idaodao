"""回读第63回父任务及原真武公共布点，保留精确来源。"""
import hashlib
import json
import mmap
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from compression import zstd
from static.world_mobs.probe_original_sources import path_hash


def main():
    audit = json.loads((ROOT/'static/story_terminal_source_audit.json').read_text('utf8'))
    source = Path(audit['source']['path'])
    output = dict(source=str(source),quests=[],npcs={},assets={},transfers=[])
    with source.open('rb') as handle, mmap.mmap(handle.fileno(),0,access=mmap.ACCESS_READ) as data:
        for qid in (9901,41601,41602,41603):
            if qid in (9901,41601):
                row = audit['source_evidence']['quests'][str(qid)]
                start,end = row['offset'],row['end_offset']
                raw = data[start:end]
                assert hashlib.sha256(raw).hexdigest()==row['sha256']
            else:
                start = data.find(f'<mQuests dwQuestID="{qid}" '.encode())
                assert start>=0,qid
                end = data.find(b'</mQuests>',start)+len(b'</mQuests>')
                raw = data[start:end]
            output['quests'].append(dict(quest=qid,offset=start,length=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(),xml=raw.decode('utf8')))
        for tid in (10150113,10150115,10150116,10150122):
            start = data.find(f'<mNpcProperty dwNpcID="{tid}" '.encode())
            assert start>=0,tid
            end = data.find(b'</mNpcProperty>',start)+len(b'</mNpcProperty>')
            assert start<end<start+200000,tid
            raw = data[start:end]
            xml = re.sub(r'\s+\[XlsProp\]="[^"]*"','',raw.decode())
            row = ET.fromstring(xml)
            output['npcs'][str(tid)] = dict(offset=start,length=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(),xml=raw.decode(),attributes=row.attrib)
    package = ROOT.parents[1]/'Cache/otherbin.sfc'
    with package.open('rb') as handle:
        magic,version,count = struct.unpack('<III',handle.read(12))
        assert (magic,version)==(0x1a434653,4)
        index = dict(struct.iter_unpack('<QI',handle.read(count*12)))
        for filename in ('MonsterPointConfig.xml','AreaCfg.xml'):
            original = 'Data\\Server\\level_007ZW\\007ZW_001\\'+filename
            offset = index.get(path_hash(original))
            assert offset is not None,original
            handle.seek(offset)
            size, = struct.unpack('<I',handle.read(4))
            raw = zstd.decompress(handle.read(size))
            xml = re.sub(r'\s+\[XlsProp\]="[^"]*"','',raw.decode())
            tree = ET.fromstring(xml)
            rows = [dict(row.attrib) for row in tree.iter()
                    if row.get('InstanceID') in ('2454','2458','2461','2462','300747','300749','300750')]
            assert rows,filename
            output['assets'][filename] = dict(path=original,archive=str(package),
                offset=offset,frame=offset+4,length=len(raw),sha256=hashlib.sha256(raw).hexdigest(),rows=rows)
    tables = json.loads((ROOT/'static/dungeons/resource_tables.json').read_text('utf8'))
    for table in tables:
        if table['source']['table_class']=='TransferTable':
            output['transfers'].extend(dict(source=table['source'],attributes=row['attributes'])
                for row in table['rows'] if row['attributes'].get('TransferId')=='260808')
    destination = Path(__file__).with_name('parent_sources.json')
    destination.write_text(json.dumps(output,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print(json.dumps(dict(quests=[r['quest'] for r in output['quests']],
        npcs=list(output['npcs']),assets={k:v['rows'] for k,v in output['assets'].items()},
        transfers=output['transfers']),ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
