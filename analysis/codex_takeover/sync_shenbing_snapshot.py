"""Send the real saved Shenbing snapshot via the owning loopback server queue.

No client/UI functions, fake upgrades, wallet writes or packet interception.
"""
import argparse,json,os
from pathlib import Path
import offline_prototype as owned
from gm_core import CommandBus
from native_shenbing_catalog import ShenbingCatalog
from shenbing_state import decode_progress
from shenbing_protocol import build_shenbing_data

HERE=Path(__file__).resolve().parent

def sync(token,actor):
    if len(token)!=32 or any(c not in '0123456789abcdef' for c in token):raise ValueError('session token')
    record_path=HERE/'offline_sessions'/f'{token}.json';record=owned.load_record(record_path)
    if record.get('state')!='running' or record.get('token')!=token:raise ValueError('owned session not running')
    handle=owned.owned_handle(record['game'])
    if not handle:raise ValueError('owned game identity no longer valid')
    owned.close(handle)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise ValueError('unsupported client')
    bus=CommandBus(HERE/'gm_commands.sqlite3')
    if bus.active_actor()!=str(actor):raise ValueError('selected actor not active')
    log=record_path.with_suffix('.server.jsonl')
    selected=None
    for line in log.read_text(encoding='utf-8').splitlines():
        event=json.loads(line)
        if event.get('kind')=='local_role_selected':selected=event['actor']
    if selected!=actor:raise ValueError('session/actor mismatch')
    name='offline_inventory.mall.json' if actor==0x10000034fa031 else f'role_inventory_{actor}.mall.json'
    document=json.loads((HERE/name).read_text(encoding='utf-8'))
    if document['actor_id']!=actor:raise ValueError('foreign inventory')
    progress=decode_progress(document['shenbing']);rows=ShenbingCatalog().snapshot_rows(progress)
    packet=build_shenbing_data(actor,rows,qls_enabled=progress['qls_enabled'],last_toggle_time=progress['last_toggle'])
    control=log.with_suffix('.control.jsonl')
    command=json.dumps(dict(action='send_native',inner_hex=packet.hex()),separators=(',',':')).encode()+b'\n'
    with control.open('ab') as stream:stream.write(command);stream.flush();os.fsync(stream.fileno())
    return dict(session=token,actor=str(actor),bytes=len(packet),rows=[dict(id=row.shenbing_id,
        chapters=[dict(id=c.zhiliao_id,level=c.level) for c in row.zhiliao]) for row in rows])

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);parser.add_argument('--actor',type=int,required=True)
    args=parser.parse_args();print(json.dumps(sync(args.session,args.actor)))
