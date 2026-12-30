"""只读mmap历史代码及当前PE；限定范围反汇编和原始引用候选。"""
import argparse
import hashlib
import json
import mmap
import re
import struct
from pathlib import Path

from capstone import Cs, CS_ARCH_X86, CS_MODE_64, CS_OP_IMM, CS_OP_MEM
from capstone.x86_const import X86_REG_RIP

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = HERE / 'partner_accessory_play_type_20261126'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


class Image:
    def __init__(self):
        self.paths = [ROOT / 'analysis/protect/out/client_text_nr2.bin', ROOT / 'XVersion/WuXia_Client_dx12.exe']
        self.handles = [path.open('rb') for path in self.paths]
        self.dump, self.pe = [mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) for handle in self.handles]
        self.mapping = json.loads((ROOT / 'analysis/protect/out/client_text_nr2.map.json').read_text(encoding='utf8'))
        peoff = struct.unpack_from('<I', self.pe, 0x3c)[0]
        assert self.pe[peoff:peoff+4] == b'PE\0\0'
        sections = struct.unpack_from('<H', self.pe, peoff + 6)[0]
        optional_size = struct.unpack_from('<H', self.pe, peoff + 20)[0]
        optional = peoff + 24
        assert struct.unpack_from('<H', self.pe, optional)[0] == 0x20b
        self.base = struct.unpack_from('<Q', self.pe, optional + 24)[0]
        self.sections = []
        for i in range(sections):
            at = optional + optional_size + 40*i
            vs, rva, rs, raw = struct.unpack_from('<IIII', self.pe, at + 8)
            self.sections.append(dict(rva=rva, size=vs, raw_size=rs, raw=raw))
        self.pdata_rva, self.pdata_size = struct.unpack_from('<II', self.pe, optional + 112 + 3*8)
        self.pdata = self.pe_offset(self.base + self.pdata_rva)
        self.md = Cs(CS_ARCH_X86, CS_MODE_64)
        self.md.detail = True

    def close(self):
        self.dump.close()
        self.pe.close()
        for handle in self.handles:
            handle.close()

    def pe_offset(self, va):
        rva = va - self.base
        for section in self.sections:
            relative = rva - section['rva']
            if 0 <= relative < section['raw_size']:
                return section['raw'] + relative
        raise ValueError(('no file-backed PE range', hex(va)))

    def rd(self, va, size):
        assert 0 <= size <= 0x20000, size
        for region in self.mapping['regions']:
            relative = va - region['va']
            if 0 <= relative and relative + size <= region['size']:
                at = region['off'] + relative
                raw = self.dump[at:at+size]
                return raw, dict(path=str(self.paths[0]), offset=at, va=va)
        at = self.pe_offset(va)
        # 不跨原section或把虚拟零填充认成原字节。
        section = next(s for s in self.sections if s['raw'] <= at < s['raw'] + s['raw_size'])
        assert at + size <= section['raw'] + section['raw_size']
        raw = self.pe[at:at+size]
        return raw, dict(path=str(self.paths[1]), offset=at, va=va)

    def bounds(self, va):
        rva, low, high = va-self.base, 0, self.pdata_size//12
        while low < high:
            mid = (low+high)//2
            begin, end, unwind = struct.unpack_from('<III', self.pe, self.pdata+mid*12)
            if rva < begin:
                high = mid
            elif rva >= end:
                low = mid+1
            else:
                return [self.base+begin, self.base+end, self.base+unwind]
        return None

    def string(self, va):
        try:
            raw, source = self.rd(va, 512)
        except ValueError:
            return None
        value = raw.split(b'\0', 1)[0]
        if 3 <= len(value) and all(0x20 <= byte <= 0x7e for byte in value):
            return dict(text=value.decode('ascii'), encoding='ascii', source=source)
        end = next((i for i in range(0, len(raw)-1, 2) if raw[i:i+2] == b'\0\0'), len(raw))
        if end >= 4:
            value = raw[:end].decode('utf-16le', errors='replace')
            if all(char.isprintable() for char in value) and any(char.isascii() or '\u4e00' <= char <= '\u9fff' for char in value):
                return dict(text=value, encoding='utf-16le', source=source)
        return None

    def instructions(self, va, size):
        raw, source = self.rd(va, size)
        result = []
        for ins in self.md.disasm(raw, va):
            refs = []
            for operand in ins.operands:
                if operand.type == CS_OP_MEM and operand.mem.base == X86_REG_RIP:
                    target = ins.address+ins.size+operand.mem.disp
                    refs.append(dict(kind='rip', target=target, string=self.string(target)))
                elif operand.type == CS_OP_IMM and ins.mnemonic.startswith(('call', 'j')):
                    refs.append(dict(kind='direct', target=operand.imm))
            result.append(dict(va=ins.address, bytes=bytes(ins.bytes).hex(), mnemonic=ins.mnemonic,
                               operands=ins.op_str, refs=refs))
        return dict(source=source, length=size, bytes=raw.hex(), sha256=sha(raw),
                    decoded_bytes=sum(len(bytes.fromhex(r['bytes'])) for r in result), instructions=result,
                    boundary_hint=self.bounds(va))


def save(label, value):
    OUT.mkdir(exist_ok=True)
    path = OUT / (label + '.json')
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['disasm', 'data', 'bounds', 'xrefs', 'callers', 'strings', 'names', 'bytefield'])
    parser.add_argument('label')
    parser.add_argument('values', nargs='+')
    args = parser.parse_args()
    image = Image()
    try:
        if args.mode == 'bounds':
            save(args.label, [dict(va=v, bounds=image.bounds(int(v, 0))) for v in args.values])
        elif args.mode == 'disasm':
            result = [image.instructions(*[int(x, 0) for x in v.split(':')]) for v in args.values]
            save(args.label, result)
            lines = []
            for row in result:
                lines.append(f'RANGE {row["source"]["va"]:#x} size={row["length"]:#x} source={row["source"]} sha256={row["sha256"]}')
                for ins in row['instructions']:
                    refs = '; '.join(hex(r['target']) + (' '+repr(r['string']['text']) if r.get('string') else '') for r in ins['refs'])
                    lines.append(f'{ins["va"]:08x} {ins["bytes"]:24} {ins["mnemonic"]:8} {ins["operands"]:48} {refs}')
            (OUT / (args.label+'.txt')).write_text('\n'.join(lines)+'\n', encoding='utf8')
        elif args.mode == 'data':
            result = []
            for value in args.values:
                va, size = [int(x, 0) for x in value.split(':')]
                raw, source = image.rd(va, size)
                result.append(dict(source=source, bytes=raw.hex(), sha256=sha(raw)))
            save(args.label, result)
        elif args.mode in ('xrefs', 'callers'):
            targets, result = {int(v, 0) for v in args.values}, []
            pattern = rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]' if args.mode == 'xrefs' else rb'[\xe8\xe9]'
            for region in image.mapping['regions']:
                for start in range(0, region['size'], 0x100000):
                    chunk = image.dump[region['off']+start:region['off']+min(start+0x100000+16, region['size'])]
                    for match in re.finditer(pattern, chunk):
                        pos = match.start()
                        length, disp = (7, 3) if args.mode == 'xrefs' else (5, 1)
                        if pos >= 0x100000 or pos+length > len(chunk):
                            continue
                        va = region['va']+start+pos
                        target = va+length+struct.unpack_from('<i', chunk, pos+disp)[0]
                        if target in targets:
                            result.append(dict(va=va, target=target, bytes=chunk[pos:pos+length].hex(), boundary_hint=image.bounds(va)))
            save(args.label, dict(method='bounded chunks, raw byte candidates, alignment and indirect graph not proved', candidates=result))
        elif args.mode == 'bytefield':
            displacement = int(args.values[0], 0)
            assert 0 <= displacement <= 127
            result = []
            for region in image.mapping['regions']:
                for start in range(0, region['size'], 0x100000):
                    chunk = image.dump[region['off']+start:region['off']+min(start+0x100000+16, region['size'])]
                    for match in re.finditer(rb'(?:[\x40-\x4f])?(?:\x0f[\xb6\xbe]|[\x80\x88\x8a\xc6\xf6])', chunk):
                        pos = match.start()
                        if pos >= 0x100000:
                            continue
                        va = region['va']+start+pos
                        ins = next(image.md.disasm(chunk[pos:pos+15], va, count=1), None)
                        if ins is None:
                            continue
                        if any(op.type == CS_OP_MEM and op.size == 1 and op.mem.disp == displacement for op in ins.operands):
                            result.append(dict(va=va, bytes=bytes(ins.bytes).hex(), mnemonic=ins.mnemonic,
                                               operands=ins.op_str, boundary_hint=image.bounds(va)))
            save(args.label, dict(method='bounded raw opcode candidates decoded one instruction; alignment not proved',
                                 displacement=displacement, candidates=result))
        elif args.mode == 'names':
            result, seen = [], set()
            for term in args.values:
                start, needle = 0, term.encode('ascii')
                while (at := image.pe.find(needle, start)) >= 0:
                    start = at+len(needle)
                    begin = image.pe.rfind(b'\0', max(at-256, 0), at)+1
                    end = image.pe.find(b'\0', at, at+512)
                    if begin in seen or end < 0 or not 0 < end-begin <= 512:
                        continue
                    raw = image.pe[begin:end]
                    if not all(0x20 <= byte <= 0x7e for byte in raw):
                        continue
                    section = next(s for s in image.sections if s['raw'] <= begin < s['raw']+s['raw_size'])
                    va = image.base+section['rva']+begin-section['raw']
                    seen.add(begin)
                    result.append(dict(text=raw.decode('ascii'), source=dict(path=str(image.paths[1]), offset=begin, va=va),
                                       bytes=raw.hex(), sha256=sha(raw)))
            save(args.label, result)
        else:
            result = []
            for term in args.values:
                for mapping, path in ((image.dump, image.paths[0]), (image.pe, image.paths[1])):
                    for encoding in ('utf-8', 'utf-16le'):
                        needle, start = term.encode(encoding), 0
                        while (at := mapping.find(needle, start)) >= 0:
                            if mapping is image.dump:
                                region = next(r for r in image.mapping['regions'] if r['off'] <= at < r['off']+r['size'])
                                va = region['va']+at-region['off']
                            else:
                                section = next(s for s in image.sections if s['raw'] <= at < s['raw']+s['raw_size'])
                                va = image.base+section['rva']+at-section['raw']
                            result.append(dict(term=term, encoding=encoding, path=str(path), offset=at, va=va))
                            start = at+len(needle)
            save(args.label, result)
    finally:
        image.close()


if __name__ == '__main__':
    main()
