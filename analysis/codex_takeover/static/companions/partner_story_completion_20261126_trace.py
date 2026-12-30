"""伙伴剧情完成链：仅分析保存载体，输出到本轮独立目录。"""
import argparse
import hashlib
import json
import re
import struct
from pathlib import Path

from trace_partner_native_bridge_20261126 import Image, DUMP_PATH, EXE_PATH, MAP_PATH

HERE = Path(__file__).resolve().parent
BUSINESS = HERE.parents[1]
OUT = HERE / 'partner_story_completion_20261126'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(label, value):
    OUT.mkdir(exist_ok=True)
    path = OUT / (label + '.json')
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(path)


def disasm(image, ranges, label):
    records, lines = [], []
    for va, size in ranges:
        row = image.instructions(va, size)
        records.append(row)
        lines.append(f'RANGE {va:#x} size={size:#x} source={row["source"]} sha256={row["sha256"]}')
        for ins in row['instructions']:
            refs = []
            for ref in ins['refs']:
                s = ref.get('string')
                refs.append(hex(ref['target']) + (' ' + repr(s['text']) if s else ''))
            lines.append(f'{ins["va"]:08x} {ins["bytes"]:24} {ins["mnemonic"]:8} {ins["operands"]:45} {"; ".join(refs)}')
    save(label, records)
    (OUT / (label + '.txt')).write_text('\n'.join(lines) + '\n', encoding='utf8')


def strings(image, terms, label):
    rows = []
    for path, data in [(DUMP_PATH, image.dump), (EXE_PATH, image.raw)]:
        for term in terms:
            for encoding in ('ascii', 'utf-16le'):
                for match in re.finditer(re.escape(term.encode(encoding)), data):
                    offset = match.start()
                    if path == EXE_PATH:
                        va = image.base + image.pe.get_rva_from_offset(offset)
                    else:
                        region = next(r for r in image.mapping['regions'] if r['off'] <= offset < r['off'] + r['size'])
                        va = region['va'] + offset - region['off']
                    rows.append(dict(path=str(path), term=term, encoding=encoding, offset=offset, va=va))
                    print(term, encoding, hex(va), hex(offset), path.name)
    save(label, dict(method='bounded literal byte search in saved carriers; no runtime observation', hits=rows))


def references(image, targets, label, mode):
    rows = []
    for region in image.mapping['regions']:
        code = image.dump[region['off']:region['off'] + region['size']]
        pattern = rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]' if mode == 'xrefs' else rb'[\xe8\xe9]'
        for match in re.finditer(pattern, code):
            at = match.start()
            size, disp = (7, 3) if mode == 'xrefs' else (5, 1)
            if at + size > len(code):
                continue
            va = region['va'] + at
            target = va + size + struct.unpack_from('<i', code, at + disp)[0]
            if target in targets:
                rows.append(dict(va=va, target=target, bytes=code[at:at + size].hex(), function_hint=image.bounds(va)))
                print(hex(va), '->', hex(target), image.bounds(va))
    save(label, dict(coverage='raw byte candidates; surrounding instruction validation required; no exhaustive indirect-reference claim', mode=mode, targets=targets, candidates=rows))


def pointers(image, targets, label):
    rows = []
    for target in targets:
        for match in re.finditer(re.escape(struct.pack('<Q', target)), image.raw):
            offset = match.start()
            va = image.base + image.pe.get_rva_from_offset(offset)
            data, source = image.rd(va, 8)
            rows.append(dict(target=target, source=source, bytes=data.hex()))
            print(hex(target), 'at', hex(va), hex(offset))
    save(label, dict(coverage='literal VA pointers in current PE; historical/current carrier identity differs', pointers=rows))


def lua_sources():
    root = BUSINESS / 'static/dungeons/event_chain/common_logic'
    names = ['Common_97935668.lua', 'Common_97959731.lua', 'Common_97916870.lua',
             'Common_97903964.lua', 'Common_60972220.lua', 'Common_97945721.lua', 'Common_45503603.lua']
    rows = []
    for name in names:
        path = root / name
        raw = path.read_bytes()
        text = raw.decode('utf8')
        event = re.search(r'DEventInstance\("INSTANCE\.(\d+)"\)', text)
        lines, offset = [], 0
        for number, line in enumerate(raw.splitlines(keepends=True), 1):
            if b'AddRewardID' in line or b'GetEventRewardCfg' in line:
                lines.append(dict(line=number, offset=offset, text=line.decode('utf8').rstrip()))
            offset += len(line)
        rows.append(dict(path=str(path), sha256=sha(raw), size=len(raw), event_id=int(event[1]) if event else None, matches=lines))
    save('lua_sources', rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['strings', 'event-strings', 'xrefs', 'callers', 'pointers', 'disasm', 'data', 'lua'])
    parser.add_argument('label')
    parser.add_argument('values', nargs='*')
    args = parser.parse_args()
    if args.mode == 'lua':
        lua_sources()
        return
    image = Image()
    if args.mode == 'strings':
        strings(image, args.values, args.label)
    elif args.mode == 'event-strings':
        rows = []
        for match in re.finditer(rb'[ -~]{5,}', image.raw):
            data = match.group()
            lower = data.lower()
            if b'event' in lower and any(t in lower for t in (b'finish', b'reward', b'complete', b'notify', b'state')):
                rows.append(dict(text=data.decode(), path=str(EXE_PATH), offset=match.start(),
                                 va=image.base+image.pe.get_rva_from_offset(match.start())))
        save(args.label, rows)
        for row in rows:
            if '??' not in row['text'] and not row['text'].startswith('.'):
                print(hex(row['va']), row['text'])
    elif args.mode in ('xrefs', 'callers'):
        references(image, [int(v, 0) for v in args.values], args.label, args.mode)
    elif args.mode == 'pointers':
        pointers(image, [int(v, 0) for v in args.values], args.label)
    elif args.mode == 'disasm':
        disasm(image, [tuple(int(part, 0) for part in v.split(':')) for v in args.values], args.label)
    elif args.mode == 'data':
        rows = []
        for value in args.values:
            va, size = (int(part, 0) for part in value.split(':'))
            data, source = image.rd(va, size)
            row = dict(source=source, size=size, sha256=sha(data), bytes=data.hex(),
                       qwords=[dict(va=va+i, value=struct.unpack_from('<Q', data, i)[0]) for i in range(0, size-7, 8)])
            rows.append(row)
            print(hex(va), repr(data))
            print([(hex(q['va']), hex(q['value'])) for q in row['qwords']])
        save(args.label, rows)


if __name__ == '__main__':
    main()
