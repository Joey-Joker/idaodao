from pathlib import Path
import hashlib,json,struct
HERE=Path(__file__).resolve().parent

def main():
    source=HERE/'73160853deca42f893023adfb675f924_agua_behaviors_v2.json'
    d=json.loads(source.read_bytes());c=d['conditions']
    if not d['capture_complete']or c['skills']['unknown_event_layouts']or c['buffs']['unknown_event_layouts']:
        raise ValueError('Complete original Agua behavior inventory required')
    skills=[]
    for r in c['skills']['rows']:
        cases=[]
        for el in r['elements']:
            for gr in el['groups']:
                for st in gr['strikes']:
                    for cs in st['cases']:
                        events=[]
                        for e in cs['events']:
                            out={k:v for k,v in e.items()if k not in('address','rtti','descriptor_raw_hex')}
                            out['rtti']=e['rtti']['rtti_name']
                            if e['type']==2:
                                raw=bytes.fromhex(e['raw_hex']);out.update(signature=struct.unpack_from('<H',raw,8)[0],enabled=raw[10],left_time=struct.unpack_from('<f',raw,12)[0],duration=struct.unpack_from('<f',raw,16)[0])
                            events.append(out)
                        cases.append(dict(usage=el['usage'],group=gr['name'],strike_time=st['time'],strike_type=st['strike_type'],case_type=cs['case_type'],events=events))
        skills.append(dict(skill=r['skill'],behavior=r['behavior'],cases=cases))
    buff=c['buffs']['rows'][0]
    for cs in buff['cases']:
        for ph in cs['phases']:
            for e in ph['events']:
                if e['type']==74:
                    raw=bytes.fromhex(e['raw_hex']);e['render_flags']={name:raw[off]for name,off in(
                        ('all_enable',88),('body_enable',89),('weapon_z_enable',90),('weapon_f_enable',91),('weapon_m_enable',92),
                        ('enable_shift_color',124),('only_show_for_self',20),('show_for_self_and_caster',21),('only_show_for_caster',22))}
    paths=[source,HERE/'agua_static_facts_20261112.json',HERE/'agua_static_facts_20261112.asm.txt',
        HERE/'agua_event_layouts_20261112_v2.json',HERE/'agua_event_layouts_20261112_v2.asm.txt']
    facts=dict(schema='original-agua-three-behavior-facts-20261112-v1',session=d['session'],game=d['game'],owner=d['owner'],
        exe_sha256=d['exe_sha256'],capture_complete=True,stable=True,read_only=True,native_calls=False,process_writes=False,
        metrics={k:d[k]for k in('bytes_read','rpm_calls','rpm_elapsed_seconds')},
        sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest()for p in paths},skills=skills,buff=buff,
        conclusions=[
            'SkillBehavior20200948 contains only EU_CHANT usage2, with all three sex cases; no EU_START or EU_DEFAULT elements exist.',
            'Root20200948 and sex children20200954/55/56 share this behavior. Root extra DEFAULT has no authored presentation element.',
            'Temporary20200949 has only EU_DEFAULT usage1 with all three sex cases, duration about2.9s.',
            'BuffBehavior401060: first sound11; second effect13, disappear20, BehaviorState44, HeaderInfo69, DynamicSkill70 and CustomEffect74; third empty.',
            'DynamicSkill70 has original vector<int>mSkillLevelGroups=[20200949] and bAddForSelf1, matching server Persist LearnSkill20200949.',
            'Disappear20 has refCount1 and SetToAttachAndLink1. This establishes original local presentation configuration only.',
            'Effect13 has no duration; original offset16/17 are PauseUnitReady flags. All584 raw bytes retained.',
            'Root CHANT animation resource duration1.8s differs from FullSkill castLength male1500/female1900ms; do not replace the original castLength with animation duration.',
            'Temporary20200949 has no original server Logic operation or matching401060 SkillOut destruction; do not infer server Buff cleanup from its2.9s animation.'],
        boundaries=[
            'Original callback server execution clock not traced; offline DEFAULT scheduling at authored castLength is a local reconstruction decision.',
            'No rendering, role, inventory or manual skill use was observed by this resource-only capture.',
            'Event layout v2 lists reflection offsets, including nested aggregate reflection members; only the specifically decoded top-level fields above are interpreted.',
            'No effect removal, model visibility policy or actor lifecycle behavior was changed.'])
    p=HERE/'agua_behavior_facts_20261112.json'
    with p.open('x',encoding='utf8')as f:json.dump(facts,f,ensure_ascii=False,indent=2)
    with p.with_suffix('.txt').open('x',encoding='utf8')as f:
        f.write('阿瓜三个原行为：严格owned RPM事实\n\n'+'\n'.join(facts['conclusions'])+'\n\n边界\n'+'\n'.join(facts['boundaries'])+'\n')
    print(json.dumps(dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest(),custom_effect=[e['render_flags']for cs in buff['cases']for ph in cs['phases']for e in ph['events']if e['type']==74]),ensure_ascii=False))

if __name__=='__main__':main()
