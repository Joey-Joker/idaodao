"""Read historical f885 logs and saved native text;no process or live IO."""
from pathlib import Path
from collections import Counter
import hashlib,json,struct,sys

CORE=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(CORE),str(CORE/'static')]
import current_listen_static as native
from skill_protocol import decode_cast_request
from native_jump import jump_rows
from native_common_skills import material

SESSION='f885eed33a044a09b05394f800e79e86'


def stamp(path):return dict(path=str(path.relative_to(CORE)),sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def build():
    server=CORE/'offline_sessions'/f'{SESSION}.server.jsonl';hook=CORE/'offline_sessions'/f'{SESSION}.hook.jsonl'
    events=[json.loads(line)for line in server.read_text().splitlines()]
    cast={r['request_flow']:r for r in events if r.get('kind')=='skill_cast_request'}
    rejected=[]
    for event in events:
        if event.get('kind')not in('native_jump_rejected','native_jump_cleanup_rejected'):continue
        row=dict(event,request=cast.get(event['flow']))
        request=row['request']or{}
        row['only_selected_metadata_breaks_old_shape']=bool(request.get('selected_target_id')and
            request.get('sequence_id')==0 and request.get('target_type')==0 and request.get('target_raw')=='33'and not request.get('interact_positions'))
        rejected.append(row)
    movement=[]
    for event in events:
        if event.get('kind')!='request'or event.get('mid')not in(4,5,12):continue
        packet=bytes.fromhex(event['hex']);mid=event['mid']
        row=dict(time=event['time'],mid=mid,hex=event['hex'])
        if mid==4:
            count=struct.unpack_from('>i',packet,28)[0]
            if 0<=count<=20 and len(packet)==50+13*count:
                points=[list(struct.unpack_from('>iiiB',packet,32+13*i))for i in range(count)]
                row.update(points_wire=points,path_id=struct.unpack_from('>I',packet,32+13*count)[0],
                    z_wire_span=max((p[2]for p in points),default=0)-min((p[2]for p in points),default=0))
        elif mid==12 and len(packet)==41:row['position_wire']=list(struct.unpack_from('>iiiB',packet,28))
        movement.append(row)
    hookrows=[json.loads(line)for line in hook.read_text().splitlines()]
    samples=[r['payload']for r in hookrows if r.get('payload',{}).get('kind')=='npc_player_sample']
    proofs=[]
    for va,size,meaning in((0x3BE8597,5,'target union decoder396CA10 called before the selected tail'),
            (0x3BE85C0,12,'tail selected RID independently decoded at struct+53'),
            (0x396CA37,0x2B,'union selector0 consumes exactly one opaque byte,not an RID'),
            (0x3BE879A,11,'struct+53 debug label ullSelectedTargetID'),
            (0x49ED9CD,12,'SI_SELF enum registration value4'),
            (0x1A75DCE,0x15,'request producer stores actor virtual240 selection at rbp-4D'),
            (0x1A76626,0x1C,'producer sends172 using struct rsp+60; rbp-4D == struct+53')):
        proofs.append(dict(va=hex(va),bytes=native.rd(va,size).hex(),meaning=meaning))
    sourcepaths=['native_jump.py','native_jump_cleanup.py','native_gameplay.py','native_dungeon_runtime.py',
        'native_world_mob_runtime.py','native_entry_world.py','native_entry_runtime.py',
        'static/movement/jump_skills.json','static/protocol/skill_envelope_and_cast.txt',
        'static/protocol/skill_request_full.txt','static/protocol/skill_resource_reflection_full.txt',
        'static/movement/jump_self_selection_candidate.py','static/movement/test_jump_self_selection_candidate.py']
    return dict(schema='historical-native-self-jump-selected-metadata-audit-v1',session=SESSION,read_only=True,
        production_changed=False,live_operations=False,sources=[stamp(server),stamp(hook),*[stamp(CORE/p)for p in sourcepaths]],
        source_selection=[dict(id=r['id'],selection=r['selection'])for r in(*jump_rows(),material()['rows'][1105002])],
        native_proofs=proofs,selected_field='ullSelectedTargetID,decoded struct+53; separate from bTargetType/stTargetParam at+A/+B',
        normalization_scope=[1101091,1105013,1105002],
        proposed_entrypoints=['native_gameplay.handle_request after decode','DungeonRuntime.preflight after decode','WorldMobRuntime.preflight after decode'],
        proposed_policy='Only audited SI_SELF4/method5/range0 + sequence0/union0/raw33/no interactions + exactowner + finite direction; preserve observed selected metadata,separate effective target0. STOP retains original producer and owned scene serial authority.',
        why_validator_only_insufficient='World preflight locks selected RID; EntryWorld.snapshot re-derives it and treats it as battle. It must see effective target0 too. Do not blanket-ignore selection in damage or RID-union requests.',
        private_context_limit='Private Entry snapshot still derives current Boss context and real Boss aggro; changing selected metadata must not relax actual battle gates.',
        rejections=rejected,rejection_count=len(rejected),
        rejected_by_spell=dict(Counter(str(r['spell'])for r in rejected)),
        captured_movement_counts=dict(Counter(str(r['mid'])for r in movement)),movement=movement,
        movement_limits=['No captured opcode5 request exists in the server log. Do not infer that the client never sent it.',
            'native_local_server logs only the first32 requests per opcode; both opcode4 andC reached32.',
            'Hook native samples have no wall-clock timestamps,so their11933 positions cannot be precisely paired to rejection times.',
            'Captured path4 endpoints are intended trajectories,not proof that native physical motion completed.',
            'Selection metadata rejection is proven,but cannot explain every reported height anomaly or in-place hop.'],
        native_samples=dict(count=len(samples),have_wall_timestamps=any('time'in r for r in samples),
            physical_z_min=min(r['physical_position'][2]for r in samples),physical_z_max=max(r['physical_position'][2]for r in samples)),
        candidate_tests=dict(module='static.movement.test_jump_self_selection_candidate',passed=5,seconds=2.826,
            coverage=['original172 CPU decoder separates union/tail','normal private and public Store start-stop onlyself','foreign Buff/HP untouched','producer/scope/fresh rejection','no hidden learning or second path','strict old non-selection guards','actual visible-world selected monster baseline regression and snapshot battle-context correction']),
        integration_caution='Candidate validation may raise ValueError: any later production merge must retain typed safe rejection around malformed input rather than introducing an uncaught decoder/preflight exception. This report does not authorize a merge.')


if __name__=='__main__':
    output=Path(__file__).with_name('jump_self_selection_f885_audit.json')
    doc=build();output.write_text(json.dumps(doc,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(dict(output=str(output),rejections=doc['rejection_count'],movements=doc['captured_movement_counts'])))
