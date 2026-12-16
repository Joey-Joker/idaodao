"""Read-only replay of owned diagnostic logs; writes only an audit artifact."""
import json,struct,hashlib
from pathlib import Path
import offline_prototype as owned
from cooldown_protocol import decode_cooldown
TOKENS=('c56207635c0244639c2c36adb0df545f','d339284798fd4558851c528f7d3e7891','207350d315ae404bace9b0ee609b514d','debf565468194d56a426c146a7d7b0dc')
report={'scope':'observed live events, not claims of all-map completion','sessions':[]}
for token in TOKENS:
    identity=owned.load_record(owned.RUNS/(token+'.json'))
    path=owned.RUNS/(token+'.server.jsonl');raw=path.read_bytes()
    rows=[json.loads(l) for l in raw.decode('utf8').splitlines()]
    instances={}
    for event in rows:
        kind=event.get('kind');inst=event.get('instance')
        if kind=='instance_admitted':instances[inst]={'id':str(inst),'map':event['map_id'],'bosses':[],'player_hits':0,'npc_hits':0,'defeated':[],'phase_events':[]}
        context=instances.get(inst)
        if context is not None:
            if kind=='dungeon_boss_spawned':context['bosses'].append({k:event[k] for k in ('stage','actor','template','name','hp','position')})
            if kind=='dungeon_player_hit':context['player_hits']+=1
            if kind=='dungeon_npc_hit':context['npc_hits']+=1
            if kind=='dungeon_boss_defeated':context['defeated'].append(dict(stage=event['stage'],complete=event['complete'],time=event['time']))
            if kind=='dungeon_boss_phase':context['phase_events'].append(dict(stage=event['stage'],phase=event['phase']))
    cooldowns=[]
    for event in rows:
        if event.get('mid')!=0x4269 or 'hex' not in event:continue
        packet=bytes.fromhex(event['hex'])
        try:actor,cds=decode_cooldown(packet)
        except ValueError:continue
        cooldowns.extend(dict(type=r.type,id=r.id,left=r.left,total=r.total,time=event['time']) for r in cds if r.type==1)
    report['sessions'].append(dict(token=token,state=identity['state'],log=str(path),sha256=hashlib.sha256(raw).hexdigest(),
        instances=list(instances.values()),skill_cooldowns=cooldowns,
        delivered=[e for e in rows if e.get('kind')=='dungeon_rewards_delivered'],
        errors=[e for e in rows if e.get('kind') in ('handler_error','control_error','server_error')]))
store=json.loads((owned.HERE/'role_inventory_281475032260659.mall.json').read_text(encoding='utf8'))
report['saved_records']=store['travel'].get('dungeons',{})
out=owned.HERE/'static/dungeons/actual_live_validation_latest.json'
out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps({'path':str(out),'maps':sorted({i['map'] for s in report['sessions'] for i in s['instances']}),
    'kills':sum(len(i['defeated']) for s in report['sessions'] for i in s['instances']),
    'type1_cooldowns':sum(len(s['skill_cooldowns']) for s in report['sessions']),
    'errors':sum(len(s['errors']) for s in report['sessions'])},ensure_ascii=False))
