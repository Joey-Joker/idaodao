from datetime import datetime
import hashlib
import json
from pathlib import Path

import capstone

ROOT = Path(__file__).resolve().parents[2]
DUMP = ROOT.parent / 'protect/out/client_text_nr2.bin'
MAP = DUMP.with_suffix('.map.json')
EXPECTED = {
    DUMP: 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061',
    MAP: 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638',
}
identities = {}
for path, expected in EXPECTED.items():
    with path.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    if digest != expected:
        raise ValueError(f'Historical snapshot identity changed: {path}')
    identities[str(path)] = digest

decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
mapping = json.loads(MAP.read_bytes())
windows = []
assembly = []
for start in (0x2BEDB10, 0x2BEE490, 0x40AF4E0):
    size = 0x240
    stop = start + size
    region, = (r for r in mapping['regions']
               if r['va'] <= start < stop <= r['va'] + r['size'])
    offset = region['off'] + start - region['va']
    with DUMP.open('rb') as stream:
        stream.seek(offset)
        data = stream.read(size)
    if len(data) != size:
        raise ValueError(f'Incomplete historical window: {start:#x}')
    instructions = [dict(address=hex(i.address), size=i.size,
                         bytes=i.bytes.hex(), mnemonic=i.mnemonic,
                         operands=i.op_str)
                    for i in decoder.disasm(data, start)]
    decoded_bytes = sum(i['size'] for i in instructions)
    windows.append(dict(window_start=hex(start), window_stop_exclusive=hex(stop),
                        mapping=region, source_offset=offset, window_bytes=size,
                        window_sha256=hashlib.sha256(data).hexdigest(),
                        decoded_bytes=decoded_bytes,
                        entire_window_decoded=decoded_bytes == size,
                        instructions=instructions,
                        function_extent='Not established by acquisition; window can include later entries.'))
    assembly.append(f'; WINDOW {start:#x}..{stop:#x} exclusive; {size} bytes; NOT a function-boundary claim')
    assembly.extend(f"{i['address']} {i['bytes']:<30} {i['mnemonic']:<8} {i['operands']}"
                    for i in instructions)
    assembly.append('')

record = dict(recorded_at=datetime.now().astimezone().isoformat(),
              authority='Historical snapshot static decode; no target execution or provider session',
              decoder='capstone ' + capstone.__version__,
              source_hashes=identities, windows=windows,
              read_bound='Exactly three windows, each 0x240 bytes',
              limitation='No server draw, probability, mutation or live activity inference from time conversion or cache query.')
target = Path(__file__).with_suffix('.json')
asm = Path(__file__).with_suffix('.asm')
if target.exists() or asm.exists():
    raise FileExistsError('Do not overwrite the recorded phase11 callee windows')
target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
asm.write_text('\n'.join(assembly), encoding='utf-8')
print(json.dumps(dict(source_hashes=identities, windows=[
    {k: v for k, v in w.items() if k != 'instructions'} for w in windows
]), ensure_ascii=False))
