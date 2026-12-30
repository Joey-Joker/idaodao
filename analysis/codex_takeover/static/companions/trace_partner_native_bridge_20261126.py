"""原生桥离线取证：历史明文代码与现有PE只读，不打开进程或分析引擎。"""
import argparse
import bisect
import hashlib
import html
import json
import mmap
import re
import struct
from pathlib import Path

import capstone
import pefile
from capstone.x86 import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = HERE / 'partner_native_bridge_20261126'
DUMP_PATH = ROOT / 'analysis/protect/out/client_text_nr2.bin'
MAP_PATH = DUMP_PATH.with_suffix('.map.json')
EXE_PATH = ROOT / 'XVersion/WuXia_Client_dx12.exe'
TERMS = ('QSUIPartnerPromoteQuestPanel', 'RequestWatchVideo', 'EnterEvent',
         'questListData', 'isVideoQuest', 'videoId', 'QRT_PARTNER_PROMOTE_WATCH_VIDEO',
         'OpenWebBrowserWithUrl', 'PARTNER_PROMOTE_WATCH', 'WatchVideo',
         'nGoalParam2', 'dwGoalParam1', 'isCompleteEvent')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def save(name, value):
    OUT.mkdir(exist_ok=True)
    target = OUT / (name + '_native_bridge_20261126.json')
    target.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print('saved', target)


class Image:
    def __init__(self):
        self.dump = DUMP_PATH.read_bytes()
        self.mapping = json.loads(MAP_PATH.read_text(encoding='utf8'))
        self.raw = EXE_PATH.read_bytes()
        self.pe = pefile.PE(data=self.raw, fast_load=True)
        self.base = self.pe.OPTIONAL_HEADER.ImageBase
        self.md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
        self.md.detail = True
        self.functions = []
        directory = self.pe.OPTIONAL_HEADER.DATA_DIRECTORY[3]
        pdata = self.pe.get_data(directory.VirtualAddress, directory.Size)
        for p in range(0, len(pdata) - 11, 12):
            begin, end, unwind = struct.unpack_from('<III', pdata, p)
            if begin and begin < end:
                self.functions.append((self.base + begin, self.base + end, self.base + unwind))
        self.functions.sort()
        self.starts = [f[0] for f in self.functions]

    def rd(self, va, size):
        for region in self.mapping['regions']:
            delta = va - region['va']
            if 0 <= delta and delta + size <= region['size']:
                offset = region['off'] + delta
                return self.dump[offset:offset + size], dict(path=str(DUMP_PATH), offset=offset, va=va)
        for section in self.pe.sections:
            delta = va - self.base - section.VirtualAddress
            if 0 <= delta and delta + size <= section.SizeOfRawData:
                offset = section.PointerToRawData + delta
                return self.raw[offset:offset + size], dict(path=str(EXE_PATH), offset=offset, va=va)
        raise ValueError(('unmapped saved range', hex(va), size))

    def string(self, va):
        try:
            data, source = self.rd(va, 192)
        except ValueError:
            return None
        candidate = data.split(b'\0')[0]
        if 3 <= len(candidate) < 192 and all(32 <= b < 127 for b in candidate):
            return dict(text=candidate.decode(), source=source)
        candidate = data[:next((i for i in range(0, len(data) - 1, 2) if data[i:i + 2] == b'\0\0'), len(data))]
        if len(candidate) >= 6 and all(candidate[i + 1] == 0 and 32 <= candidate[i] < 127 for i in range(0, len(candidate) - 1, 2)):
            return dict(text=candidate.decode('utf-16le'), source=source)
        return None

    def bounds(self, va):
        index = bisect.bisect_right(self.starts, va) - 1
        if index >= 0 and self.functions[index][0] <= va < self.functions[index][1]:
            return self.functions[index]
        return None

    def instructions(self, va, size):
        data, source = self.rd(va, size)
        rows = []
        for ins in self.md.disasm(data, va):
            refs = []
            for op in ins.operands:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    target = ins.address + ins.size + op.mem.disp
                    refs.append(dict(kind='rip_relative', target=target, string=self.string(target)))
                elif op.type == X86_OP_IMM and ins.mnemonic in ('call', 'jmp'):
                    refs.append(dict(kind='direct_branch', target=op.imm))
            rows.append(dict(va=ins.address, bytes=ins.bytes.hex(), mnemonic=ins.mnemonic, operands=ins.op_str, refs=refs))
        return dict(source=source, length=size, sha256=sha(data), bytes=data.hex(),
                    decoded_bytes=sum(len(bytes.fromhex(i['bytes'])) for i in rows), instructions=rows)


def inventory(image):
    hits = []
    sources = [(EXE_PATH, image.raw), (DUMP_PATH, image.dump)]
    base_dll = ROOT / 'XVersion/WuXia_Client_dx12Base.dll'
    if base_dll.exists():
        sources.append((base_dll, base_dll.read_bytes()))
    for path, data in sources:
        for term in TERMS:
            for encoding in ('ascii', 'utf-16le'):
                needle = term.encode(encoding)
                for match in re.finditer(re.escape(needle), data):
                    offset = match.start()
                    va = None
                    if path == EXE_PATH:
                        va = image.base + image.pe.get_rva_from_offset(offset)
                    elif path == DUMP_PATH:
                        for region in image.mapping['regions']:
                            if region['off'] <= offset < region['off'] + region['size']:
                                va = region['va'] + offset - region['off']
                    hits.append(dict(path=str(path), offset=offset, va=va, term=term, encoding=encoding))
        print(path.name, len(data), 'bytes')
    result = dict(method='ordinary static byte search, not REA Evidence or runtime observation',
                  files=[dict(path=str(path), size=len(data), sha256=sha(data)) for path, data in sources],
                  mapping_path=str(MAP_PATH), mapping_sha256=sha(MAP_PATH.read_bytes()), mapping=image.mapping,
                  sections=[dict(name=s.Name.rstrip(b'\0').decode(), va=image.base + s.VirtualAddress,
                                 virtual_size=s.Misc_VirtualSize, raw_offset=s.PointerToRawData, raw_size=s.SizeOfRawData)
                            for s in image.pe.sections],
                  tool_versions=dict(capstone=capstone.__version__, pefile=pefile.__version__),
                  limitation='saved code capture and current PE data are separate carriers; address-compatible metadata is not proof of original capture/current PE byte identity',
                  strings=hits)
    save('inventory', result)
    for row in hits:
        print(Path(row['path']).name, row['term'], row['encoding'], 'off', hex(row['offset']), 'VA', hex(row['va']) if row['va'] is not None else None)


def xrefs(image, targets, label):
    found = []
    pattern = re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in image.mapping['regions']:
        code = image.dump[region['off']:region['off'] + region['size']]
        for match in pattern.finditer(code):
            at = match.start()
            if at + 7 > len(code):
                continue
            va = region['va'] + at
            target = va + 7 + struct.unpack_from('<i', code, at + 3)[0]
            if target in targets:
                decoded = image.instructions(va, 7)
                found.append(dict(va=va, target=target, instruction=decoded, current_pe_function_hint=image.bounds(va)))
    save(label, dict(targets=targets, coverage='historical code REX 48/4c RIP-relative LEA/MOV forms; no claim of all indirect references', xrefs=found))
    for row in found:
        ins = row['instruction']['instructions'][0]
        print(hex(row['va']), '->', hex(row['target']), ins['mnemonic'], ins['operands'], 'function', row['current_pe_function_hint'])


def callers(image, targets, label):
    found = []
    for region in image.mapping['regions']:
        code = image.dump[region['off']:region['off'] + region['size']]
        for match in re.finditer(rb'[\xe8\xe9]', code):
            at = match.start()
            if at + 5 > len(code):
                continue
            va = region['va'] + at
            target = va + 5 + struct.unpack_from('<i', code, at + 1)[0]
            if target in targets:
                found.append(dict(va=va, target=target, raw=code[at:at + 5].hex(), current_pe_function_hint=image.bounds(va)))
    save(label, dict(targets=targets, coverage='raw E8/E9 relative branch candidates, require surrounding disassembly boundary validation', candidates=found))
    for row in found:
        print(hex(row['va']), '->', hex(row['target']), row['raw'], 'function', row['current_pe_function_hint'])


def pointers(image, targets, label):
    rows = []
    for target in targets:
        needle = struct.pack('<Q', target)
        for match in re.finditer(re.escape(needle), image.raw):
            offset = match.start()
            va = image.base + image.pe.get_rva_from_offset(offset)
            rows.append(dict(target=target, path=str(EXE_PATH), offset=offset, va=va, bytes=needle.hex()))
            print(hex(target), 'pointer at', hex(va), 'raw', hex(offset))
    save(label, dict(coverage='literal 64-bit VA pointers in current PE file, not historical runtime pointer state', pointers=rows))


def field_candidates(image, displacements, label):
    rows = []
    for displacement in displacements:
        needle = struct.pack('<i', displacement)
        for region in image.mapping['regions']:
            code = image.dump[region['off']:region['off'] + region['size']]
            for match in re.finditer(re.escape(needle), code):
                va = region['va'] + match.start()
                rows.append(dict(displacement=hex(displacement), immediate_va=hex(va),
                                 current_pe_function_hint=image.bounds(va)))
    save(label, dict(coverage='raw disp32 byte candidates; surrounding instruction validation required', candidates=rows))
    for row in rows:
        print(row)


def disassemble(image, ranges, label):
    output = []
    lines = []
    for va, size in ranges:
        row = image.instructions(va, size)
        output.append(row)
        lines.append(f'RANGE {va:#x} size={size:#x} source={row["source"]} sha256={row["sha256"]}')
        for ins in row['instructions']:
            refs = []
            for ref in ins['refs']:
                text = ref.get('string')
                refs.append(hex(ref['target']) + (' ' + repr(text['text']) if text else ''))
            lines.append(f'{ins["va"]:08x} {ins["bytes"]:24} {ins["mnemonic"]:8} {ins["operands"]:45} {"; ".join(refs)}')
    save(label, output)
    path = OUT / (label + '_native_bridge_20261126.txt')
    path.write_text('\n'.join(lines) + '\n', encoding='utf8')
    print('saved', path)


def data_ranges(image, addresses, size, label):
    rows = []
    for va in addresses:
        data, source = image.rd(va, size)
        rows.append(dict(source=source, length=size, sha256=sha(data), bytes=data.hex(),
                         qwords=[dict(va=va + i, value=struct.unpack_from('<Q', data, i)[0])
                                 for i in range(0, size - 7, 8)]))
    save(label, rows)


def media_resource():
    resource = json.loads((HERE / 'partner_promotion_display_resource_evidence_20261125.json').read_text(encoding='utf8'))
    source = Path(resource['source'])
    targets = {122, 205, 123, 206, 103, 104}
    objects = []
    with source.open('rb') as handle, mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
        position = 0
        while (position := data.find(b'<WebVideoCfgTable>', position)) >= 0:
            start = data.rfind(b'<NewObj ', max(0, position - 4096), position)
            end = data.find(b'</NewObj>', position) + len(b'</NewObj>')
            assert start >= 0 and position < end and end - start < 1024 * 1024
            raw = data[start:end]
            OUT.mkdir(exist_ok=True)
            path = OUT / f'media_table_{start}_native_bridge_20261126.bin'
            path.write_bytes(raw)
            rows, selected = [], []
            for match in re.finditer(rb'<m_WebVideoCfgs\s+[^>]*\bnId="[0-9]+"[^>]*/>', raw):
                attrs = {key: html.unescape(value) for key, value in
                         re.findall(r'(\w+)="([^"]*)"', match[0].decode('utf8'))}
                row_id = int(attrs['nId'])
                rows.append(row_id)
                if row_id in targets:
                    selected.append(dict(id=row_id, attributes=attrs, offset=start + match.start(),
                                         size=len(match[0]), sha256=sha(match[0])))
            objects.append(dict(path=str(source), source_size=len(data), offset=start, size=len(raw),
                                sha256=sha(raw), extracted_path=str(path), row_count=len(rows), selected=selected))
            position = end
    assert objects, 'WebVideoCfgTable not found in supplied original table carrier'
    save('media_resource', dict(method='literal original WebVideoCfgTable extraction; no URL fetch or playback',
                                targets=sorted(targets), objects=objects))
    for obj in objects:
        print('table', obj['offset'], obj['size'], 'rows', obj['row_count'])
        for row in obj['selected']:
            print(row['id'], row['attributes'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('mode', choices=('inventory', 'xrefs', 'callers', 'pointers', 'fields', 'dis', 'function', 'data', 'mediaresource'))
    parser.add_argument('addresses', nargs='*', type=lambda s: int(s, 0))
    parser.add_argument('--size', type=lambda s: int(s, 0), default=0x200)
    parser.add_argument('--label', default='selected')
    args = parser.parse_args()
    if args.mode == 'mediaresource':
        media_resource()
        raise SystemExit(0)
    image = Image()
    if args.mode == 'inventory':
        inventory(image)
    elif args.mode == 'xrefs':
        xrefs(image, args.addresses, args.label)
    elif args.mode == 'callers':
        callers(image, args.addresses, args.label)
    elif args.mode == 'pointers':
        pointers(image, args.addresses, args.label)
    elif args.mode == 'fields':
        field_candidates(image, args.addresses, args.label)
    elif args.mode == 'data':
        data_ranges(image, args.addresses, args.size, args.label)
    else:
        ranges = []
        for va in args.addresses:
            if args.mode == 'function':
                bounds = image.bounds(va)
                if bounds is None:
                    raise ValueError(('no current PE function bound hint', hex(va)))
                ranges.append((bounds[0], bounds[1] - bounds[0]))
            else:
                ranges.append((va, args.size))
        disassemble(image, ranges, args.label)
