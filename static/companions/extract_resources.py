"""Extract original Sister/Partner tables from the retained decompressed stream."""
from pathlib import Path
import hashlib
import json
import mmap
import re
import sys
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'feature_resources'))
from extract_tables import extract_at

SOURCE = HERE.parents[2] / 'server_build/out/tablebin_decomp.bin'
TAGS = ('SisterCfgTable', 'PartnerTable', 'PartnerAdvancedTable', 'PartnerParamTable',
        'PartnerGroupTable', 'PartnerExpTable', 'PartnerExpChipTable', 'PartnerQualityTable',
        'PartnerSkillTable', 'PartnerAttriTable', 'PartnerAdvTable', 'PartnerAttrTransTable',
        'PartnerFavorTable', 'PartnerFavorItemTable', 'PartnerTogetherTable',
        'PartnerDispatchTable', 'PartnerEquipTable', 'PartnerEquipForgeTable',
        'PartnerEquipProbTable', 'PartnerPromoteTable', 'PartnerChangeCommTable')


def main():
    evidence = []
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for tag in TAGS:
            cursor = 0
            count = 0
            while (hit := data.find(('<' + tag + '>').encode(), cursor)) >= 0:
                cursor = hit + len(tag) + 2
                offset, raw = extract_at(data, hit)
                name = f'{tag}_{count}'
                (HERE / (name + '.xml')).write_bytes(raw)
                root = ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', raw))
                rows = [dict(tag=node.tag, **node.attrib) for node in root.iter()
                        if len(set(node.attrib) - {'IsStaticArray', 'ArrayCount', 'XlsProp'}) > 1]
                (HERE / (name + '_rows.json')).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
                evidence.append(dict(name=name, source=str(SOURCE), offset=offset,
                                     size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), rows=len(rows)))
                print(name, len(raw), len(rows))
                count += 1
    (HERE / 'sources.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
