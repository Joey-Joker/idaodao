"""给当前所属角色发送新功能的初始显示信息；不写角色存档、不探索。"""
from pathlib import Path
import argparse
import json
import os
import sys
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import offline_prototype as owned
from gm_core import CommandBus
from fashion_encore_protocol import build_list
from fashion_encore_state import validate
from native_fashion_encore import FashionEncore

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--session', required=True)
parser.add_argument('--actor', type=int, required=True)
args = parser.parse_args()
path = HERE.parents[1] / 'offline_sessions' / (args.session + '.json')
record = owned.load_record(path)
if record['state'] != 'running' or record['token'] != args.session:
    raise ValueError('需要当前运行的所属会话')
handle = owned.owned_handle(record['game'])
if not handle:
    raise ValueError('游戏进程身份已变化')
owned.close(handle)
if owned.sha(owned.EXE) != owned.EXPECTED_EXE:
    raise ValueError('客户端版本不符')
bus = CommandBus(HERE.parents[1] / 'gm_commands.sqlite3')
if bus.active_actor() != str(args.actor):
    raise ValueError('所选角色已变化')
selected = None
log = path.with_suffix('.server.jsonl')
for line in log.read_text(encoding='utf8').splitlines():
    event = json.loads(line)
    if event.get('kind') == 'local_role_selected':
        selected = event
if selected is None or selected['actor'] != args.actor:
    raise ValueError('会话角色不符')
document = json.loads((HERE.parents[1] / f'role_inventory_{args.actor}.mall.json').read_text(encoding='utf8'))
if document['actor_id'] != args.actor:
    raise ValueError('返场显示存档角色不符')
validate(document['fashion_encore'])
mall = SimpleNamespace(actor=args.actor, store=SimpleNamespace(state=SimpleNamespace(fashion_encore=document['fashion_encore'])))
service = FashionEncore(mall, args.session, lambda *a, **kw: None)
packets = (service.initial(), build_list(service.rows({int(key) for key in service.catalog['main']})))
control = log.with_suffix('.control.jsonl')
with control.open('ab') as stream:
    for packet in packets:
        stream.write((json.dumps(dict(action='send_native', connection_id=selected['connection_id'],
            inner_hex=packet.hex())) + '\n').encode())
    stream.flush()
    os.fsync(stream.fileno())
print('已排入原生显示响应；期次', service.phase, '；角色', args.actor, '；未写角色存档')
