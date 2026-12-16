from datetime import datetime
import hashlib
import json
from pathlib import Path

import capstone

PREFIX = Path(__file__).with_name('phase11_lottery_callees_20261128')
ROOT = PREFIX.parents[2]
previous_path = PREFIX.with_suffix('.json')
meta_path = PREFIX.with_suffix('.meta.json')
previous = json.loads(previous_path.read_bytes())
metadata = json.loads(meta_path.read_bytes())
sources = {}
for name, expected in previous['source_hashes'].items():
    path = Path(name)
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'Historical source changed: {path}')
    sources[name] = actual
for path in (previous_path, meta_path):
    sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
runtime_function, = metadata['selected_runtime_functions']['0x2bedb10']
start = 0x2BEDD50
stop = int(runtime_function['end_va_exclusive'], 16)
if not 0 < stop - start <= 0x100:
    raise ValueError('Tail exceeds the separately authorized 0x100-byte bound')
dump = ROOT.parent / 'protect/out/client_text_nr2.bin'
mapping = json.loads(dump.with_suffix('.map.json').read_bytes())
region, = (r for r in mapping['regions']
           if r['va'] <= start < stop <= r['va'] + r['size'])
offset = region['off'] + start - region['va']
with dump.open('rb') as stream:
    stream.seek(offset)
    data = stream.read(stop - start)
if len(data) != stop - start:
    raise ValueError('Incomplete selected tail window')
decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
tail = []
for instruction in decoder.disasm(data, start):
    tail.append(dict(address=hex(instruction.address), size=instruction.size,
                     bytes=instruction.bytes.hex(), mnemonic=instruction.mnemonic,
                     operands=instruction.op_str))
    if instruction.mnemonic == 'ret':
        break
prefix, = (w for w in previous['windows'] if w['window_start'] == '0x2bedb10')
combined = prefix['instructions'] + tail
by_address = {int(i['address'], 16): i for i in combined}
work = [0x2BEDB10]
visited = set()
exits = set()
returns = []
calls = []
while work:
    pc = work.pop()
    if pc in visited:
        continue
    if pc not in by_address:
        exits.add(pc)
        continue
    visited.add(pc)
    item = by_address[pc]
    mnemonic = item['mnemonic']
    if mnemonic == 'ret':
        returns.append(item['address'])
        continue
    if mnemonic == 'call':
        calls.append(dict(address=item['address'], target=item['operands']))
    if mnemonic.startswith('j'):
        work.append(int(item['operands'], 16))
        if mnemonic == 'jmp':
            continue
    if mnemonic == 'int3':
        raise ValueError(f'Reachable padding at {pc:#x}')
    work.append(pc + item['size'])
record = dict(recorded_at=datetime.now().astimezone().isoformat(),
              authority='Separately authorized bounded historical tail; no target execution',
              decoder='capstone ' + capstone.__version__, source_hashes=sources,
              start=hex(start), requested_stop_exclusive=hex(stop),
              requested_bytes=len(data), source_offset=offset,
              window_sha256=hashlib.sha256(data).hexdigest(),
              decoded_bytes_through_first_ret=sum(i['size'] for i in tail),
              stopped_at_first_ret=bool(tail and tail[-1]['mnemonic'] == 'ret'),
              instructions=tail,
              combined_direct_flow=dict(entry='0x2bedb10',
                                        reachable_instructions=len(visited),
                                        returns=sorted(returns),
                                        exits_outside_decoded_body=[hex(a) for a in sorted(exits)],
                                        closed=not exits and bool(returns),
                                        calls=calls,
                                        limitation='Calls are opaque; their side effects, exceptions and targets are not expanded.'),
              production_tests_executed=0, target_execution=False,
              iat_coverage='Unchanged: 0x4eb2550 is not represented in the historical dump/map')
target = PREFIX.with_suffix('.tail.json')
asm = PREFIX.with_suffix('.tail.asm')
if target.exists() or asm.exists():
    raise FileExistsError('Do not overwrite the separately acquired tail evidence')
target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
asm.write_text('\n'.join(f"{i['address']} {i['bytes']:<30} {i['mnemonic']:<8} {i['operands']}"
                         for i in tail) + '\n', encoding='utf-8')
print(json.dumps({k: v for k, v in record.items() if k not in ('instructions', 'source_hashes')}, ensure_ascii=False))
print(asm.read_text(encoding='utf-8'))
