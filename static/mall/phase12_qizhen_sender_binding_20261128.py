from datetime import datetime
import hashlib
import json
from pathlib import Path
import re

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
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'Historical snapshot identity mismatch: {path}')
    identities[str(path)] = actual
mapping = json.loads(MAP.read_bytes())
decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
windows = []
for start, stop, relative in (
    (0x2BED710, 0x2BED7B7, 'static/fitting_lottery/fitting_config_lookup_full.txt'),
    (0x2DB7480, 0x2DB75C1, 'static/fitting_lottery/pull_gate_seasons.txt'),
):
    source = ROOT / relative
    text = source.read_text(encoding='utf-8')
    saved = {}
    for line in text.splitlines():
        match = re.match(r'^([0-9a-fA-F]{8,16})\s+([0-9a-fA-F]+)\s+', line)
        if match:
            address = int(match[1], 16)
            if start <= address < stop:
                saved[address] = bytes.fromhex(match[2])
    region, = (r for r in mapping['regions']
               if r['va'] <= start < stop <= r['va'] + r['size'])
    offset = region['off'] + start - region['va']
    with DUMP.open('rb') as stream:
        stream.seek(offset)
        raw = stream.read(stop - start)
    if len(raw) != stop - start:
        raise ValueError('Historical snapshot window is incomplete')
    instructions = list(decoder.disasm(raw, start))
    if b''.join(bytes(i.bytes) for i in instructions) != raw:
        raise ValueError('Selected window does not decode completely')
    for instruction in instructions:
        if saved.get(instruction.address) != bytes(instruction.bytes):
            raise ValueError(f'Saved instruction mismatch: {hex(instruction.address)}')
    windows.append(dict(start=hex(start), stop_exclusive=hex(stop),
        mapping=region, source_offset=offset, bytes=len(raw),
        sha256=hashlib.sha256(raw).hexdigest(), raw_hex=raw.hex(),
        saved_source=str(source), saved_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        matched_saved_instructions=len(instructions),
        instructions=[dict(address=hex(i.address), bytes=i.bytes.hex(),
                           mnemonic=i.mnemonic, operands=i.op_str) for i in instructions]))
record = dict(recorded_at=datetime.now().astimezone().isoformat(),
    method='Bounded historical static decode and complete saved-instruction byte comparison',
    source_hashes=identities, windows=windows,
    observed_edges=[
        '0x2bed71f/0x2bed750 read manager+0x28; row ID at +0 compared with requested ID; 0x2bed7a2 returns row pointer unadjusted',
        '0x2db7490 and 0x2db74aa call 0x2bed710; returned RAX copied to RDI',
        '0x2db7558 passes RDI unchanged in R8 and 0x2db755b passes activity RSI in RDX to 0x2bee850',
        '0x2db7565 bypasses item-count check if predicate AL is true; otherwise 0x2db7567 compares item count and needed amount',
        '0x2db758e uses row+0 as ssr_id; 0x2db75b0 sets opcode 0x68b2; 0x2db75bc calls sender 0x1d4f150',
    ],
    inference='The row pointer is not shifted before the free-eligibility predicate. Its true result permits this client send path despite insufficient held items.',
    limitations=[
        'Manager+0x28 table initialization/type identity is not proved by these two windows alone; field naming still requires the retained reflection/getter lineage.',
        'No target execution, account observation, random draw, item debit, server settlement, or counter advancement was observed.',
        'The caller window is partial; branch exits outside it do not establish the complete caller behavior.',
    ],
    production_changes=0, tests_run=0, newly_supported_products=0)
target = Path(__file__).with_suffix('.json')
with target.open('x', encoding='utf-8') as stream:
    json.dump(record, stream, ensure_ascii=False, indent=2)
readback = json.loads(target.read_bytes())
print(json.dumps(dict(path=str(target), window_count=len(readback['windows']),
    byte_count=sum(w['bytes'] for w in readback['windows']),
    matched_instructions=sum(w['matched_saved_instructions'] for w in readback['windows'])), ensure_ascii=False))
