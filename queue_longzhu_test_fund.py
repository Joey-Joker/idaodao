"""Idempotent GM-queue request for the user's approved one-time heart test.

Approved in this chat: add50000000 bound silver for yuan1; player activates
LingSheCiGu heart themselves, spending2 already-owned180904. No save editing.
"""
import argparse,json,uuid
from pathlib import Path
from gm_core import CommandBus
from native_role_store import load_roles

HERE=Path(__file__).resolve().parent
ACTOR=281475032260659
COMMAND=dict(action='wallet',currency='bound_silver',amount=50000000)
RECORD=HERE/'static/longzhu/test_fund_authorization.json'

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--submit',action='store_true');parser.add_argument('--retry-schema-error',action='store_true');args=parser.parse_args()
    role=next(r for r in load_roles(HERE/'offline_roles.json')if r['actor_id']==ACTOR)
    if role['name']!='yuan1' or role['career']!=5 or role['level']!=130:raise ValueError('Approved test role changed')
    if RECORD.exists():
        record=json.loads(RECORD.read_text(encoding='utf-8'))
        if record['actor']!=ACTOR or record['command']!=COMMAND:raise ValueError('Test authorization identity changed')
    else:
        record=dict(actor=ACTOR,role='yuan1',command=COMMAND,request_id=uuid.uuid4().hex,
            authorization='2026-10-31 用户明确回复：允许补充本次测试费并验收激活',
            purpose='灵蛇刺骨·劲松心元原50000000费用；玩家手动激活，180904由99到97，原货币余额可保留')
        with RECORD.open('x',encoding='utf-8')as stream:json.dump(record,stream,ensure_ascii=False,indent=2)
    if args.submit:
        bus=CommandBus(HERE/'gm_commands.sqlite3')
        if args.retry_schema_error:
            old=bus.get(record['request_id'])
            snapshot=bus.read_snapshot(ACTOR)
            if not snapshot or not snapshot.get('online'):raise ValueError('Retry requires the newly entered online role')
            if not old or old['actor']!=str(ACTOR) or old['command']!=COMMAND:raise ValueError('Retry identity mismatch')
            result=json.loads(old['result'])if old.get('result')else {}
            if old['state']!='error' or result.get('message')!='Unsupported purchase schema':raise ValueError('Only the known stale offline-worker schema error can retry')
            # Retry the same transaction ID, not a second grant. The live owner
            # still performs the normal atomic receipt/command validation.
            with bus.connect()as db:
                db.execute("UPDATE commands SET state='pending',result=NULL,finished=NULL WHERE id=? AND state='error'",(record['request_id'],))
        bus.submit(ACTOR,COMMAND,record['request_id'])
        print(json.dumps(bus.get(record['request_id']),ensure_ascii=False))
    else:print(json.dumps(record,ensure_ascii=False))

if __name__=='__main__':main()
