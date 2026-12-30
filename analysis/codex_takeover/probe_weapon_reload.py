"""Explicit current-session native gear clear/restore probe; never changes save."""
import json,time
from pathlib import Path
from native_items import build_update
root=Path(__file__).resolve().parent
record=root/'offline_sessions/2739b935f1904a2ca91a496fc95a0585.json'
if json.loads(record.read_text(encoding='utf-8')).get('state')!='running':raise RuntimeError('Session no longer running')
queue=record.with_suffix('.server.control.jsonl')
def send(packet):
    with queue.open('a',encoding='utf-8') as stream:stream.write(json.dumps({'action':'send_native','inner_hex':packet.hex()})+'\n')
send(build_update(clear=[(1,0),(1,1)]))
time.sleep(2)
send((root/'weapon_equipment_candidate.3e82.bin').read_bytes())
print('Queued equipment-slot clear then original equipment restoration; inventory save untouched.')
