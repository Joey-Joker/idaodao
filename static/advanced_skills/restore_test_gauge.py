"""Compensate the two observed repair-test casts once via the existing GM bus."""
from pathlib import Path
import argparse,json,sys,uuid
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from gm_core import CommandBus

parser=argparse.ArgumentParser();parser.add_argument('--stage',choices=('first','relogin'),default='first');args=parser.parse_args()
path=Path(__file__).with_name('test_gauge_restore.json'if args.stage=='first'else 'test_gauge_restore_relogin.json')
if path.exists():record=json.loads(path.read_text(encoding='utf-8'))
else:
    record=dict(actor=281475032260659,command=dict(action='restore_resources',scope='career'),
        request_id=uuid.uuid4().hex,purpose=('补回82f166会话flow1/2飞雀修复测试消耗的3898蜃气，仍无动作；不发货币或物品'if args.stage=='first'else '补回5ea4a82重登验收flow2/3消耗的3898蜃气，验收结束；不发货币或物品'))
    with path.open('x',encoding='utf-8')as stream:json.dump(record,stream,ensure_ascii=False,indent=2)
if record['actor']!=281475032260659 or record['command']!=dict(action='restore_resources',scope='career'):raise ValueError('Test restore identity changed')
bus=CommandBus(ROOT/'gm_commands.sqlite3');bus.submit(record['actor'],record['command'],record['request_id'])
print(json.dumps(bus.get(record['request_id']),ensure_ascii=False))
