"""Recover this pre-persistence session's verified consumptions. Dry-run by default."""
from pathlib import Path
import argparse,json,time,hashlib
from native_items import NormalItem
from native_inventory_store import save_state,load_state,SaveError
HERE=Path(__file__).resolve().parent
TOKEN='193a06e7e9624d4d84560b9815481685'
ACTOR=0x00010000034fa031
GUIDS={2220250:0x7000000000000001,2002018:0x7000000000000002}

def recover(log):
    raw=Path(log).read_bytes();events=[json.loads(line) for line in raw.splitlines() if line]
    previous=None;uses={};powers={0:(280,280),1:(500,500)}
    for event in events:
        if event.get('kind')=='inventory_initialized':
            if previous is not None:raise SaveError('Multiple inventory initializations; manual audit required')
            previous=event['items']
        elif event.get('kind')=='inventory_request':
            current=event['stacks']
            if previous is None:raise SaveError('Missing initial inventory')
            if current!=previous:
                request=event.get('request') or {};effect=event.get('effect') or {}
                if not event.get('handled') or request.get('action')!=3:
                    raise SaveError('Unaudited inventory mutation')
                old={r['template_id']:r['count'] for r in previous}
                new={r['template_id']:r['count'] for r in current}
                tid=effect.get('template_id')
                if tid not in GUIDS or old.get(tid,0)-new.get(tid,0)!=1 or any(new.get(k,0)!=v for k,v in old.items() if k!=tid):
                    raise SaveError('Consumption delta does not match effect')
                if effect.get('cooldown_ms')!=180000:raise SaveError('Unexpected cooldown')
                uses[tid]=event['time']
                index=effect['power_index']
                if index not in (0,1):raise SaveError('Unexpected power effect')
                powers[index]=(effect['after'],effect['maximum'])
            previous=current
    if previous is None:raise SaveError('No inventory state in log')
    if len({r['template_id'] for r in previous})!=len(previous):raise SaveError('Cannot infer split GUIDs')
    items=[NormalItem(r['template_id'],GUIDS[r['template_id']],r['count'],r['position']) for r in previous]
    return items,powers,uses,hashlib.sha256(raw).hexdigest()

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--apply',action='store_true');args=ap.parse_args()
    log=HERE/'offline_sessions'/(TOKEN+'.server.jsonl');target=HERE/'offline_inventory.json'
    items,powers,uses,digest=recover(log)
    now=time.time();mono=time.monotonic()
    ready={tid:mono+stamp+180-now for tid,stamp in uses.items() if stamp+180>now}
    report=dict(source=str(log),sha256=digest,target=str(target),actor=ACTOR,
                items=[vars(i) for i in items],last_successful_use_epoch=uses,powers=powers,
                remaining_cooldown_seconds={k:v-mono for k,v in ready.items()},applied=False)
    if args.apply:
        if target.exists():raise SaveError('Refusing to overwrite an existing inventory save')
        save_state(target,ACTOR,items,powers,ready,wall_now=now,mono_now=mono)
        restored=load_state(target,ACTOR,wall_now=now,mono_now=mono)
        assert restored.items==sorted(items,key=lambda i:i.position)
        report['applied']=True
        target.with_suffix('.migration.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2))
