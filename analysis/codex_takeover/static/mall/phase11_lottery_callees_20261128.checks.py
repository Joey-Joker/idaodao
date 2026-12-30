from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_name('phase11_lottery_callees_20261128')
raw_path = PREFIX.with_suffix('.json')
meta_path = PREFIX.with_suffix('.meta.json')
raw = json.loads(raw_path.read_bytes())
meta = json.loads(meta_path.read_bytes())
sources = {}
for name, expected in raw['source_hashes'].items():
    path = Path(name)
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'Historical source changed: {path}')
    sources[name] = actual
for path in (raw_path, meta_path, ROOT / 'static/mall/phase11_qizhen_counter_slice_20261128.json',
             ROOT / 'static/fitting_lottery/clock_iat.json'):
    sources[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()

scopes = {0x2BEDB10: 0x2BEDD50, 0x2BEE490: 0x2BEE4DF, 0x40AF4E0: 0x40AF517}
flows = []
for window in raw['windows']:
    start = int(window['window_start'], 16)
    end = scopes[start]
    by_address = {int(i['address'], 16): i for i in window['instructions']
                  if start <= int(i['address'], 16) < end}
    work = [start]
    visited = set()
    returns = []
    exits = set()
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
        next_pc = pc + item['size']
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
        work.append(next_pc)
    selected = [by_address[a] for a in sorted(visited)]
    body = b''.join(bytes.fromhex(i['bytes']) for i in selected)
    flows.append(dict(entry=hex(start), selected_scope_stop_exclusive=hex(end),
                      reachable_instructions=len(visited), return_sites=sorted(returns),
                      direct_exits_outside_scope=[hex(a) for a in sorted(exits)],
                      intraprocedural_direct_flow_closed=not exits and bool(returns),
                      calls=calls, reachable_instruction_bytes=len(body),
                      reachable_instruction_sha256=hashlib.sha256(body).hexdigest(),
                      note='Calls treated as opaque potentially returning edges; callee internals not modeled.'))
if flows[0]['direct_exits_outside_scope'] != ['0x2bedd50']:
    raise ValueError('Unexpected first-callee truncation boundary')
if not all(f['intraprocedural_direct_flow_closed'] for f in flows[1:]):
    raise ValueError('Lookup or conversion wrapper direct flow is incomplete')
if flows[1]['calls']:
    raise ValueError('Unexpected call in the leaf lookup')

dump = ROOT.parent / 'protect/out/client_text_nr2.bin'
mapping = json.loads(dump.with_suffix('.map.json').read_bytes())
slots = []
with dump.open('rb') as stream:
    for address in (0x4EB2538, 0x4EB2550):
        regions = [r for r in mapping['regions']
                   if r['va'] <= address < address + 8 <= r['va'] + r['size']]
        if not regions:
            slots.append(dict(slot_va=hex(address), available=False,
                              reason='Outside every recorded historical dump region; no bytes read.'))
            continue
        region, = regions
        offset = region['off'] + address - region['va']
        stream.seek(offset)
        data = stream.read(8)
        if len(data) != 8:
            raise ValueError('Incomplete selected historical IAT slot')
        slots.append(dict(slot_va=hex(address), available=True, source_offset=offset, bytes_hex=data.hex(),
                          pointer=hex(struct.unpack('<Q', data)[0])))
old_clock = json.loads((ROOT / 'static/fitting_lottery/clock_iat.json').read_bytes())
old_time = old_clock['iat']['0x4eb2538']['address']
old_comparison = dict(saved_clock_time64_pointer=old_time,
                      comparison=(old_time.lower() == slots[0]['pointer'].lower()
                                  if slots[0]['available'] else 'unavailable'),
                      limitation='Pointer equality alone does not establish same process snapshot or exact conversion export.')
record = dict(recorded_at=datetime.now().astimezone().isoformat(),
              method='Offline direct-control-flow checks; two requested 8-byte IAT slots checked against recorded region coverage',
              source_hashes=sources, flows=flows, historical_iat_slots=slots,
              saved_clock_comparison=old_comparison,
              first_callee_missing_tail_bytes=0x2BEDE16 - 0x2BEDD50,
              prior_attempt=dict(exit_code=1,
                                 reason='The requested IAT slots are outside the historical map; corrected the evidence reader to record missing coverage, without inventing bytes.'),
              production_tests_executed=0, target_execution=False,
              checks_passed=['source hashes', 'lookup closed direct flow',
                             'wrapper closed direct flow', 'first callee explicitly truncated'])
target = PREFIX.with_suffix('.checks.json')
if target.exists():
    raise FileExistsError('Do not overwrite the callee evidence checks')
target.write_text(json.dumps(record, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print(json.dumps({k: v for k, v in record.items() if k != 'source_hashes'}, ensure_ascii=False))
