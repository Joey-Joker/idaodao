from datetime import datetime
import hashlib
import json
from pathlib import Path

import capstone

ROOT = Path(__file__).resolve().parents[2]
dump = ROOT.parent / 'protect/out/client_text_nr2.bin'
mapping = dump.with_suffix('.map.json')
hashes = {}
for path, expected in ((dump, 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'),
                       (mapping, 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638')):
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError('Historical source identity mismatch: ' + str(path))
    hashes[str(path)] = actual
start, stop = 0x2D48E30, 0x2D49030
region, = (r for r in json.loads(mapping.read_bytes())['regions']
           if r['va'] <= start < stop <= r['va'] + r['size'])
offset = region['off'] + start - region['va']
with dump.open('rb') as stream:
    stream.seek(offset)
    raw = stream.read(stop - start)
if len(raw) != stop - start:
    raise ValueError('Incomplete bounded native window')
decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
decoder.detail = True
todo, instructions, exits, calls = [start], {}, [], []
while todo:
    address = todo.pop()
    if address in instructions:
        continue
    if not start <= address < stop:
        exits.append(dict(address=hex(address), reason='outside window'))
        continue
    decoded = list(decoder.disasm(raw[address - start:], address, count=1))
    if not decoded:
        exits.append(dict(address=hex(address), reason='undecodable'))
        continue
    ins = decoded[0]
    if address + ins.size > stop:
        raise ValueError('Instruction crosses the extraction boundary')
    instructions[address] = dict(address=hex(address), bytes=ins.bytes.hex(),
        mnemonic=ins.mnemonic, operands=ins.op_str)
    if ins.group(capstone.CS_GRP_CALL):
        calls.append(dict(address=hex(address), target=ins.op_str))
    if ins.group(capstone.CS_GRP_RET) or ins.mnemonic in ('int3', 'ud2'):
        continue
    if ins.group(capstone.CS_GRP_JUMP):
        if ins.operands[0].type == capstone.x86.X86_OP_IMM:
            todo.append(ins.operands[0].imm)
        else:
            exits.append(dict(address=hex(address), reason='indirect jump', target=ins.op_str))
        if ins.mnemonic == 'jmp':
            continue
    todo.append(address + ins.size)
rows = [instructions[a] for a in sorted(instructions)]
record = dict(recorded_at=datetime.now().astimezone().isoformat(), product=11491,
    seed='original_status_reader named by qinglong_activity_status_and_ticket_verification_20261121.json; historical candidate start, not current PE boundary certification',
    native_source_hashes=hashes, start=hex(start), stop_exclusive=hex(stop),
    region=region, offset=offset, raw_hex=raw.hex(), raw_sha256=hashlib.sha256(raw).hexdigest(),
    window_bytes=len(raw), reachable_instructions=len(rows), instructions=rows, exits=exits, calls=calls,
    limits='Single bounded static CFG. Calls are opaque and assumed to return. No game execution, live account state, active event selection, random draw or production change.')
out = Path(__file__).with_suffix('.json')
with out.open('x', encoding='utf-8') as stream:
    json.dump(record, stream, ensure_ascii=False, indent=2)
saved = json.loads(out.read_bytes())
if saved['raw_hex'] != raw.hex() or saved['instructions'] != rows:
    raise ValueError('Saved native evidence failed readback')
print(json.dumps({key: saved[key] for key in ('recorded_at', 'reachable_instructions', 'exits', 'calls')}))
for row in rows:
    print(row['address'], row['mnemonic'], row['operands'])
