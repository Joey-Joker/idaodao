"""Recreate only original already-present service NPCs through the owned server."""
import argparse,json,re
from pathlib import Path
import offline_prototype as owned
from npc_protocol import NpcSpawn,build_npc_leave,build_npc_spawn
from native_world_npcs import initial_camp_info,SERVICE_CAMP,SERVICE_NATURE

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--session',required=True);args=parser.parse_args()
    if not re.fullmatch('[0-9a-f]{32}',args.session):raise ValueError('Invalid session token')
    path=owned.RUNS/(args.session+'.json');record=owned.load_record(path)
    if record.get('state')!='running' or record.get('token')!=args.session:raise RuntimeError('Session is not running')
    handle=owned.owned_handle(record['game'])
    if not handle:raise RuntimeError('Owned game identity changed')
    owned.close(handle)
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Unsupported client')
    log=path.with_suffix('.server.jsonl')
    events=[json.loads(line) for line in log.read_text(encoding='utf-8').splitlines()]
    selected=next(e for e in reversed(events) if e['kind']=='local_role_selected')
    maps=[e for e in events if e['kind']=='npc_scene_ready' and e['time']>=selected['time']]
    if not maps or maps[-1]['map_id']!=10001:raise RuntimeError('Expected current Jiuhua scene')
    manifest=json.loads((Path(__file__).resolve().parent/'static/npc/jiuhua_world_npcs.json').read_text(encoding='utf-8'))
    points={p['instance_id']:p for p in manifest['npcs']};packets=[initial_camp_info()];updated=[]
    for instance in (55031,172):
        event=next(e for e in reversed(events) if e['kind']=='npc_spawned' and e['instance']==instance and e['time']>=maps[-1]['time'])
        if any(e['kind']=='npc_left_visibility' and e['actor']==event['actor'] and e['time']>event['time'] for e in events):continue
        row=points[instance];definition=manifest['definitions'][str(row['template_id'])]
        if event['template']!=row['template_id'] or event['map_id']!=10001 or definition['type']!=1:raise RuntimeError('NPC source mismatch')
        x,y,z,layer=event['position']
        if (x,y)!=(int(row['position']['x']),int(row['position']['y'])):raise RuntimeError('NPC placement mismatch')
        npc=NpcSpawn(event['actor'],row['template_id'],x,y,z,layer=layer,name=definition['name'],
                     level=definition['level'],instance_id=instance,hp=(1,1),camp=SERVICE_CAMP,nature=SERVICE_NATURE)
        packets.extend((build_npc_leave(npc.actor),build_npc_spawn(npc)));updated.append(instance)
    if not updated:raise RuntimeError('No nearby source NPCs remain present')
    control=log.with_suffix('.control.jsonl')
    # Do not truncate commands from another local development session.
    with control.open('a',encoding='utf-8') as stream:
        for packet in packets:stream.write(json.dumps(dict(action='send_native',inner_hex=packet.hex()))+'\n')
    print(json.dumps(dict(session=args.session,recreated=updated,noncombat_hp=[1,1],camp=SERVICE_CAMP,nature=SERVICE_NATURE)))

if __name__=='__main__':main()
