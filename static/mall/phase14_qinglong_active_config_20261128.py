from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

import capstone

ROOT = Path(__file__).resolve().parents[2]
MALL = ROOT / 'static/mall'
cfg_path = MALL / 'phase14_qinglong_cfg_20261128.bin'
cfg_raw = cfg_path.read_bytes()
if hashlib.sha256(cfg_raw).hexdigest() != '07f3502ff48a1b9ef54577c9784370eed65fb1c491855b6b84e4e382578fcfea':
    raise ValueError('QinglongCfg saved window changed')
headers = re.findall(r'<m_Items\s+id="[^>]+>', cfg_raw.decode('utf-8'))
rows = [dict(re.findall(r'([A-Za-z0-9_]+)="([^"]*)"', text)) for text in headers]
if len(rows) != 20:
    raise ValueError('Expected twenty original Qinglong configs')

dump = ROOT.parent / 'protect/out/client_text_nr2.bin'
map_path = dump.with_suffix('.map.json')
hashes = {}
for path, expected in ((dump, 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'),
                       (map_path, 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638')):
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError('Historical native source mismatch: ' + str(path))
    hashes[str(path)] = actual
start, stop = 0x2D4C280, 0x2D4C380
region, = (r for r in json.loads(map_path.read_bytes())['regions']
           if r['va'] <= start < stop <= r['va'] + r['size'])
offset = region['off'] + start - region['va']
with dump.open('rb') as stream:
    stream.seek(offset)
    raw = stream.read(stop - start)
if len(raw) != stop - start:
    raise ValueError('Incomplete native window')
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
    decoded = list(decoder.disasm(raw[address-start:], address, count=1))
    if not decoded:
        exits.append(dict(address=hex(address), reason='undecodable'))
        continue
    ins = decoded[0]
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
record = dict(recorded_at=datetime.now().astimezone().isoformat(), product=11491,
    cfg_source_sha256=hashlib.sha256(cfg_raw).hexdigest(), cfg_count=len(rows),
    cfg_fields=sorted({key for row in rows for key in row}), cfg_rows=rows,
    native_source_hashes=hashes, start=hex(start), stop_exclusive=hex(stop),
    region=region, source_offset=offset, raw_hex=raw.hex(), window_bytes=len(raw),
    window_sha256=hashlib.sha256(raw).hexdigest(), reachable_instructions=len(instructions),
    instructions=[instructions[a] for a in sorted(instructions)], direct_exits=exits, calls=calls,
    limitations=['Static table enumeration does not choose a current active config or prove an event is open.',
                 'Native window is bounded; calls are opaque and assumed to return.',
                 'No game execution, account state, random draw, debit or award observed.'])
out = Path(__file__).with_suffix('.json')
with out.open('x', encoding='utf-8') as stream:
    json.dump(record, stream, ensure_ascii=False, indent=2)
checked = json.loads(out.read_bytes())
print(json.dumps({key:checked[key] for key in ('recorded_at','cfg_count','cfg_fields',
    'reachable_instructions','direct_exits','calls')}, ensure_ascii=False, indent=2))
for row in checked['instructions']:
    print(row['address'], row['mnemonic'], row['operands'])
