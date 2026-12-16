"""Read-only summary of owned runtime, wallet grant and saved heart progress."""
from pathlib import Path
import argparse,collections,json,re,sqlite3
ROOT=Path(__file__).resolve().parents[2]

def check(session):
    if not re.fullmatch('[0-9a-f]{32}',session):raise ValueError('Invalid owned session')
    events=[]
    with (ROOT/'offline_sessions'/f'{session}.server.jsonl').open(encoding='utf-8')as stream:
        for line in stream:
            if line.endswith('\n'):events.append(json.loads(line))
    relevant=[r for r in events if r.get('kind') in ('local_role_selected','wudu_advanced_entry','cultivation_committed','cultivation_rejected','cultivation_sync_error','gm_commands_processed')]
    packets=collections.Counter();requests=collections.Counter()
    for event in events:
        mid=event.get('mid')
        if event.get('kind')=='request' and (mid in (0x1997,0x433a,0x433e,0x4340,0x4348)):requests[hex(mid)]+=1
        if event.get('kind') in ('response','scheduled_response'):
            if mid in (0x1998,0x4349,0x433b,0x161,0x162,0x1b8):packets[hex(mid)]+=1
            if mid==0xda3:
                raw=bytes.fromhex(event['hex'])
                if len(raw)>23 and raw[20]==1 and raw[22]==40:packets['DA3/type40']+=1
    actor=281475032260659
    doc=json.loads((ROOT/f'role_inventory_{actor}.mall.json').read_text(encoding='utf-8'))
    progress=doc.get('cultivation',{}).get('longzhu',{})
    with sqlite3.connect((ROOT/'gm_commands.sqlite3').as_uri()+'?mode=ro',uri=True)as db:
        row=db.execute('select state,result from commands where id=?',('17d2bc2fc244428f87dfd6662fcc975f',)).fetchone()
    return dict(session=session,events=relevant[-18:],native_responses=dict(packets),native_requests=dict(requests),
        save_version=doc['version'],test_fund_state=row[0]if row else None,
        wallet={key:doc['wallets'][key]for key in ('silver','bound_silver')},
        material=[dict(guid=r['guid'],count=r['count'],position=r['position'])for r in doc['items']if r['template_id']==180904],
        longzhu=progress)

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('session');args=parser.parse_args()
    print(json.dumps(check(args.session),ensure_ascii=False,indent=2))
