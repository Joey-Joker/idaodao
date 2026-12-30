"""Bounded NPC data probes on the one identity-verified owned game."""
from pathlib import Path
import datetime,json,time
import frida
import offline_prototype as owned
HERE=Path(__file__).resolve().parent
def main():
    matches=[]
    for path in owned.RUNS.glob('*.json'):
        record=owned.load_record(path)
        if record.get('state')!='running' or not record.get('game'):continue
        handle=owned.owned_handle(record['game'])
        if handle:owned.close(handle);matches.append((path,record))
    if len(matches)!=1:raise RuntimeError('Expected exactly one owned game')
    path,record=matches[0]
    if owned.sha(owned.EXE)!=owned.EXPECTED_EXE:raise RuntimeError('Unsupported client build')
    root=HERE/'static/npc'
    plan=json.loads((root/'probe_plan.json').read_text(encoding='utf-8'))
    sources=[]
    for name in plan['sources']:
        source=(root/name).resolve()
        if not source.is_relative_to(root.resolve()):raise ValueError('Probe source outside NPC directory')
        sources.append(source.read_text(encoding='utf-8'))
    script_source='\n'.join(sources)
    if 'NPC_GROUND_SAMPLE' in script_source:
        from native_movement_state import MovementState
        events=[json.loads(s) for s in path.with_suffix('.server.jsonl').open(encoding='utf-8')]
        selected=next((r for r in reversed(events) if r['kind']=='local_role_selected'),None)
        if selected is None:raise RuntimeError('Enter a character before the ground probe')
        maps=[r['map_id'] for r in events if r['kind']=='equipment_scene_ready_sync' and r['time']>=selected['time']]
        if not maps or maps[-1]!=10001:raise RuntimeError('Ground probe requires the loaded Jiuhua map')
        movement=MovementState(selected['actor'],(0,0,0,0))
        for event in events:
            if event['kind']!='request' or event['time']<selected['time'] or event.get('mid') not in (4,12):continue
            inner=bytes.fromhex(event['hex'])
            if int.from_bytes(inner[16:24],'big')==selected['actor']:movement.observe(event['mid'],inner)
        if not movement.sampled:raise RuntimeError('Walk a few steps before the ground probe')
        sample=dict(actor=selected['actor'],map_id=10001,position=movement.position)
        script_source=script_source.replace('NPC_GROUND_SAMPLE',json.dumps(sample))
    if 'NPC_IMAGE_HEX' in script_source:
        script_source=script_source.replace('NPC_IMAGE_HEX',json.dumps((root/'spawn_native_fixture.bin').read_bytes().hex()))
    if 'NPC_WIRE_HEX' in script_source:
        script_source=script_source.replace('NPC_WIRE_HEX',json.dumps((root/'spawn_wire_hp_fixture.bin').read_bytes()[12:].hex()))
    if 'CAMP_WIRE_HEX' in script_source:
        script_source=script_source.replace('CAMP_WIRE_HEX',json.dumps((root/'camp_codec_fixture.bin').read_bytes()[12:].hex()))
    if 'SPAWN_CAMP_HEX' in script_source:
        script_source=script_source.replace('SPAWN_CAMP_HEX',json.dumps((root/'spawn_camp_codec_fixture.bin').read_bytes()[12:].hex()))
    if 'SHENBING_DATA_HEX' in script_source:
        script_source=script_source.replace('SHENBING_DATA_HEX',json.dumps((HERE/'static/shenbing/shenbing_codec_fixture.bin').read_bytes()[20:].hex()))
    target=root/('runtime_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S'));target.mkdir()
    (target/'identity.json').write_text(json.dumps({'session':str(path),'game':record['game'],'purpose':plan['purpose']}),encoding='utf-8')
    def message(data,binary):
        with (target/'events.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(data,ensure_ascii=False)+'\n')
        if binary is not None and data.get('payload',{}).get('kind')=='npc_spawn_codec_check':
            (target/'spawn_encoded_fixture.bin').write_bytes(binary)
    session=frida.get_local_device().attach(record['game']['pid'])
    try:
        script=session.create_script(script_source);script.on('message',message);script.load()
        print('NPC probe ready: '+str(target),flush=True)
        until=time.monotonic()+min(180,max(1,plan.get('seconds',1)))
        while time.monotonic()<until:time.sleep(.2)
    finally:session.detach()
    print(json.dumps({'output':str(target)}),flush=True)
if __name__=='__main__':main()
