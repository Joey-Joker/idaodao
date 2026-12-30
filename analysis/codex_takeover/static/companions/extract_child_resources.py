"""从原 TableBin 提取师妹实际使用的 Child 域配置。"""
import hashlib
import json
import mmap
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'feature_resources'))
from extract_tables import extract_at
ROOT = HERE.parents[3]
SOURCE = ROOT / 'analysis/server_build/out/tablebin_decomp.bin'


def main():
    catalog = json.loads((ROOT / 'analysis/server_build/out/table_catalog_full.json').read_text(encoding='utf-8'))
    # 原目录使用的 keys 外壳可能包含统计区；只从 class 目录取具体表名。
    names = sorted({name for group in catalog.values() if isinstance(group, dict)
                    for name in group if re.fullmatch(r'Child[A-Za-z0-9_]*Table', name)})
    if not names:
        raise ValueError('Child table catalog is empty')
    evidence = []
    with SOURCE.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for name in names:
            cursor = 0
            count = 0
            while (hit := data.find(('<' + name + '>').encode(), cursor)) >= 0:
                cursor = hit + len(name) + 2
                offset, raw = extract_at(data, hit)
                target = HERE / f'{name}_{count}'
                target.with_suffix('.xml').write_bytes(raw)
                root = ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]', rb'\1', raw))
                rows = [dict(tag=node.tag, **node.attrib) for node in root.iter()
                        if len(set(node.attrib) - {'IsStaticArray', 'ArrayCount', 'XlsProp'}) > 1]
                target.with_name(target.name + '_rows.json').write_text(
                    json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
                row = dict(table=name, index=count, source=str(SOURCE), offset=offset,
                           size=len(raw), sha256=hashlib.sha256(raw).hexdigest(), rows=len(rows))
                evidence.append(row)
                print(json.dumps(row, ensure_ascii=False), flush=True)
                count += 1
    (HERE / 'child_sources.json').write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()
