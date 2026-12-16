"""分类字段候选归属；每次读取一个原代码范围，不加载大载体。"""
import json
from pathlib import Path

from partner_accessory_play_type_20261126_trace import Image, OUT, save


def main():
    image = Image()
    try:
        candidates = json.loads((OUT / 'byte64_candidates.json').read_text(encoding='utf8'))['candidates']
        groups = {}
        for row in candidates:
            if row['boundary_hint']:
                groups.setdefault(tuple(row['boundary_hint']), []).append(row)
        result = []
        for bounds, rows in sorted(groups.items()):
            start, end, _ = bounds
            if end-start > 0x20000:
                result.append(dict(bounds=list(bounds), skipped='over128KiB', candidates=rows))
                continue
            record = image.instructions(start, end-start)
            by_va = {row['va']: row for row in record['instructions']}
            aligned = [row for row in rows if row['va'] in by_va]
            strings = sorted({ref['string']['text'] for ins in record['instructions'] for ref in ins['refs']
                              if ref.get('string') and ref['string']['encoding'] == 'ascii'})
            callees = sorted({ref['target'] for ins in record['instructions'] for ref in ins['refs']
                              if ref['kind'] == 'direct' and ins['mnemonic'] == 'call'})
            result.append(dict(bounds=list(bounds), retained_source=record['source'], sha256=record['sha256'],
                               decoded_bytes=record['decoded_bytes'], size=record['length'],
                               aligned_candidates=aligned, strings=strings, direct_callees=callees))
        save('byte64_owner_classification', dict(scope='selected byte+0x64 opcode candidates; not complete alias/data-flow coverage',
                                                candidate_count=len(candidates), owners=result))
        print('owners', len(result), 'with aligned candidates', sum(bool(row.get('aligned_candidates')) for row in result))
        for row in result:
            if row.get('aligned_candidates') and (any(t in s.lower() for s in row['strings'] for t in ('equip', 'accessory', 'partner', 'playtype', 'play_type'))
                or 0x4814500 in row['direct_callees']):
                print([hex(v) for v in row['bounds'][:2]], [(hex(r['va']), r['operands']) for r in row['aligned_candidates']], row['strings'][:22])
    finally:
        image.close()


if __name__ == '__main__':
    main()
