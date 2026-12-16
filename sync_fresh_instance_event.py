"""One truthful zero-event initialization for the owned inspection session."""
import json
from pathlib import Path
import offline_prototype as owned
from static.dungeons.designer_event_protocol import fresh_full_data,actor_membership

HERE=Path(__file__).resolve().parent

def main():
    live=[]
    for path in owned.session_paths():
        record=owned.load_record(path)
        if record.get('state')!='running' or not record.get('game'):continue
        handle=owned.owned_handle(record['game'])
        if handle:owned.close(handle);live.append((path,record))
    if len(live)!=1:raise RuntimeError('Expected one owned game')
    path,record=live[0]
    if not (HERE/'instance_entry_probe.flag').exists():raise RuntimeError('Not an inspection')
    events=[json.loads(line) for line in path.with_suffix('.server.jsonl').open(encoding='utf-8')]
    actor=next(e['actor'] for e in reversed(events) if e['kind']=='local_role_selected')
    save=HERE/f'role_inventory_{actor}.mall.json'
    state=json.loads(save.read_text(encoding='utf-8'))
    context=state['travel']['instance']
    if (context is None or context['map_id']!=10940 or context['plane_id']!=504342
        or context['phase']!='active' or state['travel']['pending'] is not None
        or context['hp'] or context['dead'] or context['casts']):
        raise RuntimeError('Not an untouched active single instance')
    ready=next(e for e in reversed(events) if e['kind']=='instance_scene_ready')
    if ready['instance']!=context['id'] or ready['actor']!=actor or not ready['inspection']:
        raise RuntimeError('Instance ownership changed')
    marker=path.with_suffix('.designer-zero-sync.json')
    if marker.exists():raise RuntimeError('Already initialized this session')
    packets=[fresh_full_data(13200,context['created']),actor_membership(actor,13200)]
    if owned.load_record(path)['state']!='running':raise RuntimeError('Session changed')
    if json.loads(save.read_text(encoding='utf-8'))['travel']['instance']!=context:
        raise RuntimeError('Instance changed')
    with path.with_suffix('.server.control.jsonl').open('a',encoding='utf-8') as stream:
        for packet in packets:stream.write(json.dumps(dict(action='send_native',inner_hex=packet.hex()))+'\n')
    result=dict(session=path.stem,actor=actor,instance=context['id'],logic_id=13200,
                progress='fresh_zero',packet_sizes=[len(p) for p in packets])
    marker.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result),flush=True)

if __name__=='__main__':main()
