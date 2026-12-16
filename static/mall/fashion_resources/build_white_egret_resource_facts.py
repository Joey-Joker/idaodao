from pathlib import Path
import hashlib,json,struct
HERE=Path(__file__).resolve().parent

def main():
    source=HERE/'6d2f68035bf141a1adf3f19b898ac37f_white_egret_resources.json'
    d=json.loads(source.read_bytes());c=d['conditions'];buffs=c['buffs'];skills=c['skills']
    if not d['capture_complete']or skills['unknown_event_layouts']or buffs['behaviors']['unknown_event_layouts']:
        raise ValueError('Complete exact White Egret resources required')
    row=buffs['definitions']['parts'][0]['rows'][0]
    if row['id']!=400719 or row['behavior']!=400719 or any(fn['frames']for fn in row['functions'].values()):
        raise ValueError('Original White Egret zero-QS Buff contract changed')
    for r in skills['rows']:
        raw=bytes.fromhex(r['raw_fullskill_hex']);r['cast_type']=struct.unpack_from('<i',raw,0x54)[0];r['cast_length_ms']=struct.unpack_from('<f',raw,0x5c)[0]
        for el in r['elements']:
            for gr in el['groups']:
                for st in gr['strikes']:
                    for cs in st['cases']:
                        for e in cs['events']:
                            if e['type']==2:
                                raw=bytes.fromhex(e['raw_hex']);e.update(signature=struct.unpack_from('<H',raw,8)[0],enabled=raw[10],
                                    left_time=struct.unpack_from('<f',raw,12)[0],duration=struct.unpack_from('<f',raw,16)[0])
    paths=[source,HERE/'white_egret_dependency_facts_20261112.json',HERE/'white_egret_npc_20186031.original.xml',
        HERE/'white_egret_avatar_30000512.original.xml']
    result=dict(schema='original-white-egret-root-birth-native-resources-facts-v1',read_only=True,capture_complete=True,
        session=d['session'],game=d['game'],owner=d['owner'],exe_sha256=d['exe_sha256'],
        metrics={k:d[k]for k in('bytes_read','rpm_calls','rpm_elapsed_seconds','max_rpm_bytes','max_rpm_seconds')},
        sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in paths},definition=row,
        categories=buffs['categories']['rows'],buff_behaviors=buffs['behaviors']['rows'],skill_behaviors=skills['rows'],
        function_references=buffs['function_references'],
        conclusions=['Original root20182907 is CT_INSTANT0/castLength0,behavior20182907;one EU_DEFAULT usage1 element,no START/CHANT.',
            'Default attacker strike45/case0 has original animation1s,Effect13 leftTime0.4,Buff1002,Weapon23 None/hidden3s/revert1,KeyEvent49;defender strike0 case0 is empty.',
            'Buff400719 has behavior/group400719,param0,level1,maxStack0,show/debuff/removable/highlight flags0.',
            'All9original400719 QS functions are null. Fixed categories[0,0,0,0],extra vector empty. No new Skill/Buff/template ID referenced.',
            'BuffBehavior400719 inventory has2events:Effect13 fx_name sc_blfz_juanzhou,leftTime0.325114;HeaderInfo69 hides indicator and selected effect via its explicit enable flags.',
            'Original Born400719 belongs to spawned NPC20186031,not the player. Persist argument0 remains literal.',
            'The root animation plus NPC body/avatar/Born presentation dependencies are now source-qualified;no extra server ID discovered in Buff functions.',
            'NPC entrance interaction remains separate:2018603100/type50,condition949/type81,eventGroup745/type3 params700256,0,0,0. Buff400719 has no teleport QS operation.'],
        implementation_advice=['Preserve one root DEFAULT and the original source-declared NPC20186031/Born400719 projection;do not fabricate CHANT or apply portal effect to player.',
            'Keep original battle/map gates. Use explicit local spawn placement/lifetime policy only where Respawn21 contract remains unknown.',
            'Do not claim complete white-egret entrance interaction until its actual condition/event behavior is supported. Do not reinterpret event700256 as a mapID.',
            'No additional runtime resource request required by current Buff QS graph;follow NPC function/event semantics using their existing fixed original rows.'],
        boundaries=['Passive cached-resource capture only;actual root animation/portal appearance/click interaction have not been visually accepted.',
            'Root Effect13 full native584bytes retained,but its separate fxName string was not dereferenced in this capture. No unknown event layouts remain.',
            'HeaderInfo69 mPickableEnable0 leaves pickability untouched;do not interpret it as disabling interaction.',
            'Unknown Respawn21arg4=300 is not certified TTL or seconds. No process writes/native calls/resource loading/restart/production edits.'])
    out=HERE/'white_egret_resource_facts_20261112.json'
    with out.open('x',encoding='utf8')as f:json.dump(result,f,ensure_ascii=False,indent=2)
    with out.with_suffix('.txt').open('x',encoding='utf8')as f:f.write('召白鹭固定原生资源\n\n'+'\n'.join(result['conclusions'])+'\n\n实现建议\n'+'\n'.join(result['implementation_advice'])+'\n\n边界\n'+'\n'.join(result['boundaries']))
    print(json.dumps(dict(path=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),buff_cases=[(cs['sex'],[(ph['name'],len(ph['events']))for ph in cs['phases']])for r in buffs['behaviors']['rows']for cs in r['cases']])))

if __name__=='__main__':main()
