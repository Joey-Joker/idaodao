from datetime import datetime
import hashlib
import json
from pathlib import Path

import capstone

ROOT = Path(__file__).resolve().parents[2]
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
expected = {
    DUMP: 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061',
    MAP: 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638',
}
hashes = {}
for path, value in expected.items():
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != value:
        raise ValueError(f'Historical snapshot identity mismatch: {path}')
    hashes[str(path)] = actual
start, stop = 0x1BAC9E0, 0x1BACA60
mapping = json.loads(MAP.read_bytes())
region, = (r for r in mapping['regions']
           if r['va'] <= start < stop <= r['va'] + r['size'])
offset = region['off'] + start - region['va']
with DUMP.open('rb') as stream:
    stream.seek(offset)
    raw = stream.read(stop-start)
if len(raw) != stop-start:
    raise ValueError('Historical window is incomplete')
decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
instructions = []
for i in decoder.disasm(raw,start):
    instructions.append(dict(address=hex(i.address),size=i.size,bytes=i.bytes.hex(),
                             mnemonic=i.mnemonic,operands=i.op_str))
    if i.mnemonic == 'ret':
        break
record = dict(recorded_at=datetime.now().astimezone().isoformat(),
    method='Bounded historical static decode; stops at first RET, no target execution',
    source_hashes=hashes,region=region,source_offset=offset,
    start=hex(start),stop_exclusive=hex(stop),window_bytes=len(raw),
    raw_hex=raw.hex(),window_sha256=hashlib.sha256(raw).hexdigest(),
    instructions=instructions,
    limitations=['First RET is not provider-certified function extent; unresolved branches remain unknown.',
                 'Return value is derived from static instructions, not observed process memory.'])
path = Path(__file__).with_suffix('.json')
with path.open('x',encoding='utf-8') as stream:
    json.dump(record,stream,ensure_ascii=False,indent=2)
readback=json.loads(path.read_bytes())
print(json.dumps(readback,ensure_ascii=False))
