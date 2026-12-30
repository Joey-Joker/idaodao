from datetime import datetime
import hashlib
import json
from pathlib import Path
import capstone

ROOT = Path(__file__).resolve().parents[2]
dump = ROOT.parent / 'protect/out/client_text_nr2.bin'
mapping_file = dump.with_suffix('.map.json')
hashes = {}
for path, expected in ((dump, 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061'),
                       (mapping_file, 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638')):
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'Historical source identity mismatch: {path}')
    hashes[str(path)] = actual
start, stop = 0x2DB746E, 0x2DB7480
region, = (r for r in json.loads(mapping_file.read_bytes())['regions']
           if r['va'] <= start < stop <= r['va'] + r['size'])
offset = region['off'] + start - region['va']
with dump.open('rb') as stream:
    stream.seek(offset)
    raw = stream.read(stop-start)
expected_raw = bytes.fromhex('e86d55dffe488bc84438bc24e00000007526')
if raw != expected_raw:
    raise ValueError('Receiver prefix differs from saved pull_gate_seasons excerpt')
decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
instructions = [dict(address=hex(i.address), bytes=i.bytes.hex(), mnemonic=i.mnemonic,
                     operands=i.op_str) for i in decoder.disasm(raw,start)]
if sum(len(bytes.fromhex(i['bytes'])) for i in instructions) != len(raw):
    raise ValueError('Incomplete decode')
caller = ROOT / 'static/mall/phase12_qizhen_sender_binding_20261128.json'
caller_record = json.loads(caller.read_bytes())
window, = (w for w in caller_record['windows'] if int(w['start'],16)==stop)
record = dict(recorded_at=datetime.now().astimezone().isoformat(), source_hashes=hashes,
    start=hex(start),stop_exclusive=hex(stop),source_offset=offset,region=region,
    window_bytes=len(raw),raw_hex=raw.hex(),window_sha256=hashlib.sha256(raw).hexdigest(),
    instructions=instructions,adjacent_saved_window=dict(path=str(caller),
        sha256=hashlib.sha256(caller.read_bytes()).hexdigest(),start=window['start'],stop=window['stop_exclusive']),
    conclusion='0x2db746e calls manager getter; 0x2db7473 copies RAX to RCX. Only CMP, Jcc and RDX LEA occur before either 0x2db7490 or 0x2db74aa calls row lookup. Both therefore use this manager on these local paths.',
    limitations=['No runtime observation, full caller boundary, loader success, or settlement proven.'])
out=Path(__file__).with_suffix('.json')
with out.open('x',encoding='utf-8') as stream:
    json.dump(record,stream,ensure_ascii=False,indent=2)
print(json.dumps(json.loads(out.read_bytes()),ensure_ascii=False,indent=2))
