"""只读文件服务PE；保存有界反汇编，不加载或执行目标程序。"""
from pathlib import Path
import bisect
import hashlib
import json
import re
import struct
import sys

import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

SOURCE = Path(r'D:\天涯明月刀\GameFileSystem_x64.exe')
OUT = Path(__file__).resolve().parent / 'medal_resources'
RAW = SOURCE.read_bytes()
PE = pefile.PE(data=RAW)
BASE = PE.OPTIONAL_HEADER.ImageBase
MD = Cs(CS_ARCH_X86, CS_MODE_64)
MD.detail = True
DIRECTORY = PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
PDATA = PE.get_data(DIRECTORY.VirtualAddress, DIRECTORY.Size)
FUNCTIONS = [struct.unpack_from('<III', PDATA, i) for i in range(0, len(PDATA)-11, 12)]
STARTS = [BASE + row[0] for row in FUNCTIONS]
IMPORTS = {item.address: group.dll.decode() + '!' + (item.name.decode() if item.name else str(item.ordinal))
           for group in PE.DIRECTORY_ENTRY_IMPORT for item in group.imports}


def function(va):
    row = FUNCTIONS[bisect.bisect_right(STARTS, va)-1]
    start, end = BASE + row[0], BASE + row[1]
    if not start <= va < end:
        raise ValueError(f'No runtime function containing {va:#x}')
    return start, end


def disassemble(start, size):
    if not 0 < size <= 0x6000:
        raise ValueError('Disassembly must be bounded to 24 KiB')
    lines = [f'RANGE {start:#x} .. {start+size:#x}']
    for ins in MD.disasm(PE.get_data(start-BASE, size), start):
        notes = []
        for op in ins.operands:
            if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                target = ins.address + ins.size + op.mem.disp
                note = IMPORTS.get(target)
                if note is None:
                    blob = PE.get_data(target-BASE, 160).split(b'\0', 1)[0]
                    if 3 <= len(blob) <= 159 and all(32 <= b < 127 for b in blob):
                        note = blob.decode('ascii')
                notes.append(f'[{target:#x}] {note or ""}')
        lines.append(f'{ins.address:011x} {ins.mnemonic:8} {ins.op_str:48} {"; ".join(notes)}')
    return '\n'.join(lines) + '\n'


def string_xrefs():
    terms = [b'GFSShareMemory', b'GFSDoneEvent', b'GFSStartEvent', b'PackZstd Error:', b'SFC_ZSTD_LEVEL']
    targets = {}
    for term in terms:
        start = 0
        while (hit := RAW.find(term, start)) >= 0:
            start = hit + len(term)
            targets[BASE + PE.get_rva_from_offset(hit)] = term.decode()
    rows = []
    for section in PE.sections:
        if not section.Characteristics & 0x20000000:
            continue
        code = section.get_data()
        pattern = re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
        for match in pattern.finditer(code):
            ins = next(MD.disasm(code[match.start():match.start()+7], BASE + section.VirtualAddress + match.start(), count=1), None)
            if ins is None:
                continue
            for op in ins.operands:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    target = ins.address + ins.size + op.mem.disp
                    if target in targets:
                        start, end = function(ins.address)
                        rows.append({'term': targets[target], 'xref': hex(ins.address), 'start': hex(start), 'end': hex(end)})
    report = {'source': str(SOURCE), 'sha256': hashlib.sha256(RAW).hexdigest(),
              'process_access': False, 'target_execution': False, 'xrefs': rows}
    (OUT / 'gfs_file_service_xrefs_20261112.json').write_text(json.dumps(report, indent=2)+'\n', encoding='utf8')
    return rows


if __name__ == '__main__':
    if len(sys.argv) == 3:
        start, size = (int(arg, 0) for arg in sys.argv[1:])
        path = OUT / f'gfs_file_service_{start:x}_20261112.txt'
        path.write_text(disassemble(start, size), encoding='utf8')
        print(path)
    else:
        print(json.dumps(string_xrefs()))
