"""Read-only analysis of saved DX12 executable regions plus current PE metadata.

Does not load or execute the client. All printed instruction addresses are VAs.
The capture's provenance is historical; no claim of live byte equivalence is made.
"""
from pathlib import Path
import hashlib
import json
import re
import struct
import sys

import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

ROOT = Path(__file__).resolve().parents[3]
DUMP_PATH = ROOT / 'analysis/protect/out/client_text_nr2.bin'
MAP_PATH = DUMP_PATH.with_suffix('.map.json')
EXE_PATH = ROOT / 'XVersion/WuXia_Client_dx12.exe'
DUMP = DUMP_PATH.read_bytes()
MAP = json.loads(MAP_PATH.read_text(encoding='utf-8'))
PE = pefile.PE(str(EXE_PATH), fast_load=True)
IB = PE.OPTIONAL_HEADER.ImageBase
MD = Cs(CS_ARCH_X86, CS_MODE_64)
MD.detail = True


def rd(va, size):
    for region in MAP['regions']:
        offset = va - region['va']
        if 0 <= offset and offset + size <= region['size']:
            start = region['off'] + offset
            return DUMP[start:start+size]
    rva = va - IB
    if rva < 0:
        return b''
    for sec in PE.sections:
        offset = rva - sec.VirtualAddress
        if 0 <= offset and offset + size <= sec.SizeOfRawData:
            return PE.get_data(rva, size)
    return b''


def string(va):
    data = rd(va, 180).split(b'\0')[0]
    if len(data) < 3:
        return None
    if all(32 <= x < 127 for x in data):
        return data.decode('ascii')
    return None


def dis(va, size):
    print(f'\nRANGE {va:#x} .. {va+size:#x}')
    for ins in MD.disasm(rd(va, size), va):
        notes = []
        for op in ins.operands:
            if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                target = ins.address + ins.size + op.mem.disp
                notes.append(f'[{target:#x}] {string(target) or ""}')
        print(f'{ins.address:08x} {ins.bytes.hex():24} {ins.mnemonic:8} {ins.op_str:42} {"; ".join(notes)}')


def strings_and_xrefs():
    targets = {}
    raw = EXE_PATH.read_bytes()
    for term in (b'XYGameServer.fcf', b'InitServerModule', b'UseListenServer', b'TrainListenServer', b'noLauncher', b'CurrentSetting', b'UseRawSocket'):
        start = 0
        while (off := raw.find(term + b'\0', start)) >= 0:
            start = off + 1
            try:
                va = IB + PE.get_rva_from_offset(off)
            except pefile.PEFormatError:
                continue
            targets[va] = term.decode()
            print(f'STRING {va:#x} raw={off:#x} {term.decode()}')
    # Deliberately bounded to common RIP-relative LEA/MOV forms. Not proof of no indirect consumers.
    pattern = re.compile(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]')
    for region in MAP['regions']:
        code = DUMP[region['off']:region['off']+region['size']]
        for match in pattern.finditer(code):
            at = match.start()
            if at + 7 > len(code):
                continue
            va = region['va'] + at
            target = va + 7 + struct.unpack_from('<i', code, at + 3)[0]
            if target in targets:
                print(f'XREF {va:#x} -> {target:#x} {targets[target]}')


if __name__ == '__main__':
    if len(sys.argv) == 3:
        dis(int(sys.argv[1], 0), int(sys.argv[2], 0))
    else:
        print('IDENTITY', json.dumps({'exe': str(EXE_PATH), 'sha256': hashlib.sha256(EXE_PATH.read_bytes()).hexdigest(), 'dump': str(DUMP_PATH), 'dump_sha256': hashlib.sha256(DUMP).hexdigest(), 'map': MAP}, ensure_ascii=False))
        strings_and_xrefs()
        for va, size in [(0x37b0a80, 0x20), (0x37b12d0, 0x1f0), (0x37b14c0, 0x980)]:
            dis(va, size)
