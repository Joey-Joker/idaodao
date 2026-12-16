from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

import capstone
import pefile

ROOT = Path(__file__).resolve().parents[2]
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
PE = ROOT.parents[1] / 'XVersion/WuXia_Client_dx12.exe'
expected = {
    DUMP: 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061',
    MAP: 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638',
    PE: 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',
}
hashes = {}
for path, value in expected.items():
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != value:
        raise ValueError(f'Source identity mismatch: {path}')
    hashes[str(path)] = actual

start, stop = 0x2BED120, 0x2BED4B3
mapping = json.loads(MAP.read_bytes())
region, = (r for r in mapping['regions']
           if r['va'] <= start < stop <= r['va'] + r['size'])
offset = region['off'] + start - region['va']
with DUMP.open('rb') as stream:
    stream.seek(offset)
    raw = stream.read(stop - start)
if len(raw) != stop - start:
    raise ValueError('Incomplete static window')
decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
decoder.detail = True
todo, instructions, exits, calls = [start], {}, [], []
while todo:
    address = todo.pop()
    if address in instructions:
        continue
    if not start <= address < stop:
        exits.append(hex(address))
        continue
    ins, = tuple(decoder.disasm(raw[address-start:], address, count=1))
    row = dict(address=hex(address), bytes=ins.bytes.hex(),
               mnemonic=ins.mnemonic, operands=ins.op_str)
    rip_targets = []
    for op in ins.operands:
        if op.type == capstone.x86.X86_OP_MEM and op.mem.base == capstone.x86.X86_REG_RIP:
            rip_targets.append(hex(ins.address + ins.size + op.mem.disp))
    if rip_targets:
        row['rip_targets'] = rip_targets
    instructions[address] = row
    next_address = address + ins.size
    if ins.group(capstone.CS_GRP_CALL):
        calls.append(dict(address=hex(address), target=ins.op_str))
    if ins.group(capstone.CS_GRP_RET):
        continue
    if ins.group(capstone.CS_GRP_JUMP):
        if ins.operands[0].type != capstone.x86.X86_OP_IMM:
            exits.append(f'Indirect branch at {hex(address)}: {ins.op_str}')
        else:
            todo.append(ins.operands[0].imm)
        if ins.mnemonic == 'jmp':
            continue
    todo.append(next_address)

saved = ROOT / 'static/fitting_lottery/table_getters.txt'
saved_matches = []
for line in saved.read_text(encoding='utf-8').splitlines():
    match = re.match(r'^([0-9a-fA-F]{8})\s+([0-9a-fA-F]+)\s+', line)
    if match:
        address, data = int(match[1], 16), bytes.fromhex(match[2])
        if start <= address and address + len(data) <= stop:
            if raw[address-start:address-start+len(data)] != data:
                raise ValueError(f'Saved excerpt mismatch at {hex(address)}')
            saved_matches.append(hex(address))

pe = pefile.PE(str(PE), fast_load=True)
string_va, string_size = 0x568CEA8, 32
string_rva = string_va - pe.OPTIONAL_HEADER.ImageBase
section = pe.get_section_by_rva(string_rva)
if section is None:
    raise ValueError('String is outside PE sections')
string_offset = section.PointerToRawData + string_rva - section.VirtualAddress
if not section.PointerToRawData <= string_offset < string_offset + string_size <= section.PointerToRawData + section.SizeOfRawData:
    raise ValueError('String window is not fully file-backed')
with PE.open('rb') as stream:
    stream.seek(string_offset)
    string_raw = stream.read(string_size)
string_text = string_raw.split(bytes((0,)), 1)[0].decode('ascii')
if string_text != 'Data.Table.SSR.SSRCfgTable':
    raise ValueError('Unexpected table name')
pe.close()

record = dict(recorded_at=datetime.now().astimezone().isoformat(),
    method='Bounded static direct-flow decode, calls assumed to return; no native execution',
    source_hashes=hashes, start=hex(start), stop_exclusive=hex(stop),
    region=region, source_offset=offset, window_bytes=len(raw),
    raw_hex=raw.hex(), window_sha256=hashlib.sha256(raw).hexdigest(),
    reachable_instructions=len(instructions), direct_exits=sorted(set(exits)), calls=calls,
    instructions=[instructions[a] for a in sorted(instructions)],
    saved_excerpt=dict(path=str(saved), sha256=hashlib.sha256(saved.read_bytes()).hexdigest(),
                       matching_instructions=len(saved_matches), addresses=saved_matches),
    pe_string=dict(va=hex(string_va), rva=hex(string_rva), file_offset=string_offset,
                   section=section.Name.rstrip(bytes((0,))).decode('ascii'),
                   bytes=string_size, raw_hex=string_raw.hex(), text=string_text),
    limitations=['Window is a prefix, not a complete or provider-certified function.',
                 'PE string and historical text dump are distinct source artifacts.',
                 'No actual account eligibility, draw settlement, or counter updates established.'])
out = Path(__file__).with_suffix('.json')
with out.open('x', encoding='utf-8') as stream:
    json.dump(record, stream, ensure_ascii=False, indent=2)
readback = json.loads(out.read_bytes())
print(json.dumps({key: readback[key] for key in ('recorded_at','window_bytes',
    'reachable_instructions','direct_exits','calls','saved_excerpt','pe_string')},
    ensure_ascii=False, indent=2))
