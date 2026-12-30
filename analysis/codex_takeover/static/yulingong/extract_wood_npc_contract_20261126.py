"""按已留NPC索引的精确偏移提取震木原始NPC事件，不扫描归档。"""
from pathlib import Path
import hashlib
import json
import mmap
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
DEST = ROOT / 'static/yulingong/wood_skill_source_20261126'
INDEX = ROOT / 'static/npc/npc_xml_definitions.json'
SOURCE = ROOT.parent / 'server_build/out/tablebin_decomp.bin'


def main():
    rows = []
    with INDEX.open('rb') as index_file, SOURCE.open('rb') as source_file, \
            mmap.mmap(index_file.fileno(), 0, access=mmap.ACCESS_READ) as index, \
            mmap.mmap(source_file.fileno(), 0, access=mmap.ACCESS_READ) as source:
        for template in (2692001, 2692002, 2692003, 2692007, 2692008, 2692009):
            marker = f'"dwNpcID":"{template}"'.encode()
            found = index.find(marker)
            assert found >= 0 and index.find(marker, found + len(marker)) < 0
            start = index.rfind(b'{"source_offset":', 0, found)
            record, _ = json.JSONDecoder().raw_decode(index[start:start + 8192].decode('utf8'))
            offset = record['source_offset']
            end = source.find(b'</mNpcProperty>', offset, offset + 128 * 1024)
            assert end >= offset
            end += len(b'</mNpcProperty>')
            raw = source[offset:end]
            row = ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))
            assert row.tag == 'mNpcProperty' and row.attrib['dwNpcID'] == str(template)
            assert all(row.attrib[k] == v for k, v in record['attributes'].items())
            filename = f'wood_npc_{template}.original.xml'
            output = DEST / filename
            if output.exists():
                assert output.read_bytes() == raw
            else:
                output.write_bytes(raw)
            events = {}
            for child in row:
                if not child.tag.endswith('Func'):
                    continue
                actions = []
                for action in child.iter('mAction'):
                    if 'mName' in action.attrib:
                        actions.append(dict(name=action.attrib['mName'],
                            params=[p.attrib for p in action.findall('./mParams/mParams')]))
                events[child.tag] = dict(actions=actions,
                    expression_xml=ET.tostring(child, encoding='unicode'))
            rows.append(dict(template_id=template, offset=offset, length=len(raw),
                sha256=hashlib.sha256(raw).hexdigest(), file=filename,
                attributes=row.attrib, events=events))
    result = dict(source=str(SOURCE), source_bytes=SOURCE.stat().st_size,
        index=str(INDEX), index_sha256=hashlib.sha256(INDEX.read_bytes()).hexdigest(),
        rows=rows, boundary='精确原始XML行；按事件保留完整表达式，actions仅为检索视图，不抹去条件。')
    (DEST / 'wood_npc_contract.json').write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps([dict(id=r['template_id'], offset=r['offset'], length=r['length'],
        event_action_counts={k: len(v['actions']) for k, v in r['events'].items()})
        for r in rows], ensure_ascii=False))


if __name__ == '__main__':
    main()
