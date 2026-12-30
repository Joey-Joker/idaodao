"""Join retained original condition, behavior, Buff and selected Knack evidence.

Static files only. No process access, formula evaluation or passive grants.
"""
from pathlib import Path
import copy,hashlib,json,math,struct
CORE=Path(__file__).resolve().parents[2]
SESSION='65b19ffb1e734b85860f414ad20e25c2'
OUT=CORE/'static/combat/career_enhancement_resources.json'

def build():
    sources={}
    def read(name):
        raw=(CORE/name).read_bytes();sources[name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
        return json.loads(raw)
    manifest=read('static/combat/entry_condition_manifest.json')
    reflection_path='static/protocol/skill_resource_reflection_full.txt'
    raw=(CORE/reflection_path).read_bytes();sources[reflection_path]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
    groups=read('static/knack/deco_groups.json');enums=read('static/shenbing/deco_enums.json')
    rows={};actions=[];refs={'ID':set(),'Group':set(),'Category':set()};literals={}
    for n in range(1,7):
        name=f'static/combat/{SESSION}_entry_conditions_batch{n}.json';d=read(name)
        if not d['capture_complete']or not d['stable']or d['conditions']['expression_errors']:raise ValueError('Original batch incomplete')
        for row in d['conditions']['rows']:
            compact={}
            for fname,function in row['functions'].items():
                frames=[]
                if function.get('error'):raise ValueError('Unknown original expression')
                for f in function.get('frames',[]):
                    cf={k:[dict(name=c['operation_name'],arguments=[v['value']for v in c['arguments']],
                        flags=[v['flag']for v in c['arguments']])for c in f[k]]for k in('conditions','operations')}
                    cf['index']=f['index'];frames.append(cf)
                    for c in cf['conditions']:
                        a=c['arguments']
                        if c['name']=='IsHaveBuff'and len(a)>2 and a[1]in refs and a[2].isdigit():refs[a[1]].add(int(a[2]))
                    for op in cf['operations']:
                        if op['name']in('AddBuff','ChangeSkillBehavior','ComboCut','ComboToSchannel','CastSkill'):
                            edge=dict(skill=row['id'],function=fname,frame=f['index'],conditions=cf['conditions'],
                                operation=op,source=name,row_sha256=row['raw_sha256'])
                            actions.append(edge)
                            a=op['arguments']
                            if op['name']=='AddBuff'and len(a)==8 and a[2].isdigit():
                                bid=int(a[2]);refs['ID'].add(bid);literals.setdefault(str(bid),[]).append(edge)
                compact[fname]=dict(null=function.get('null',function.get('pointer')=='0x0'),frames=frames)
            raw=bytes.fromhex(row['raw_hex'])
            if hashlib.sha256(raw).hexdigest()!=row['raw_sha256']:raise ValueError('Original full-row hash mismatch')
            gid,sn,param=struct.unpack_from('<iif',raw,0x98)
            group=dict(type=struct.unpack_from('<i',raw,0x78)[0],id=gid,sequence_number=sn,parameter=param,
                raw_hex=raw[0x98:0xa4].hex(),layout_source=reflection_path,
                reflection_addresses=['0x49ebc62','0x49ec212','0x49ec2dc','0x49ec3a6'],parameter_unit=None)
            rows[str(row['id'])]=dict(id=row['id'],behavior=row['behaviorID'],children=row['subSkills']['values'],
                group=group,functions=compact,source=name,row_sha256=row['raw_sha256'])
    if len(rows)!=325:raise ValueError('Frozen325 closure differs')
    timings={}
    phase=read('static/careers/staged_cast_candidates.json')
    for row in phase['all_rows']:
        phases=[]
        for p in row.get('phases',[]):
            times=[]
            for c in p.get('cases',[]):
                t=c.get('strikeTime')
                if type(t)in(int,float)and math.isfinite(t)and t>=0:times.append(t)
                for a in c.get('animations',[]):
                    if a.get('enabled')and all(type(a.get(k))in(int,float)and math.isfinite(a[k])and a[k]>=0 for k in('leftTime','duration')):
                        times.append(a['leftTime']+a['duration'])
            phases.append(dict(usage=p['usage'],bound_seconds=max(times)if times else None,
                cases=copy.deepcopy(p.get('cases',[])),selection_proved=False))
        timings.setdefault(str(row['behavior']),[]).append(dict(skill=row['skill'],cast_type=row['castType'],
            cast_length_ms=row['castLengthMs'],phases=phases,source='static/careers/staged_cast_candidates.json',
            scope='attacker animations/cases only; maximum is a guard, not proved selected-case timing'))
    motion=read('static/careers/all_motion_candidate_plan.json')
    motions={str(r['behavior']):dict(source='static/careers/all_motion_candidate_plan.json',
        original_events=r.get('events',[]),non_default_movement=r.get('nonDefaultMovement'))for r in motion['rows']}
    gaibang=read('static/combat/gaibang_xp_stage_plan.json')
    buffs={};conflicts=[]
    for name,key in [('static/advanced_skills/wudu_full_domain_audit.json','actual_buff_rows'),
                     ('static/advanced_skills/tracking_runtime_audit.json','buffs'),
                     ('static/advanced_skills/wudu_regeneration_runtime_audit.json','buffs')]:
        doc=read(name)
        for row in doc[key]:
            if type(row)is not dict or not all(k in row for k in('id','group','categories')):continue
            value={k:copy.deepcopy(row[k])for k in('id','group','categories','level','maxStack','behavior','flags')if k in row}
            value['source']=name;value['lifetime_seconds']=None
            old=buffs.get(str(row['id']))
            if old and any(old.get(k)!=value.get(k)for k in('group','categories')):conflicts.append(row['id']);continue
            buffs.setdefault(str(row['id']),value)
    if conflicts:raise ValueError('Retained original Buff metadata disagreement '+str(conflicts))
    root_coverage=[];combos={}
    for root in manifest['roots']:
        bids=sorted({rows[str(s)]['behavior']for s in root['closure_ids']if rows[str(s)]['behavior']})
        root_coverage.append(dict(career=root['career'],root=root['root'],already_gaibang=root['root']==13400001,
            behaviors=bids,timing_known=[b for b in bids if str(b)in timings],
            missing_behavior_timing=[b for b in bids if str(b)not in timings]))
        rootrow=rows[str(root['root'])]
        if rootrow['group']['type']==1:
            children=[rows[str(s)]for s in rootrow['children']];gs=rootrow['group'];problems=[]
            if any(c['group']['type']!=2 or c['group']['id']!=gs['id']for c in children):problems.append('child_not_same_original_COMBO_group')
            sns=[c['group']['sequence_number']for c in children]
            if sorted(sns)!=list(range(1,len(children)+1)):problems.append('original_sequence_numbers_not_unique_contiguous_1_to_N')
            ordered=sorted(children,key=lambda c:c['group']['sequence_number'])if not problems else []
            combos[str(root['root'])]=dict(entry=root['root'],career=root['career'],original_entry_group=gs,
                original_vector=rootrow['children'],original_SN_order=[c['id']for c in ordered],problems=problems,
                original_numbered_members=[dict(skill=c['id'],group=c['group'])for c in children],
                official_dispatch_or_parameter_units_proved=False,
                differences=['Original COMBO/COMBO_ENTRY labels and same-group SN establish authored numbering, not server trigger/automatic execution.',
                    'Only a declared offline dispatcher may schedule these members; original gates and conditions still apply.'])
    return dict(schema='original-career-enhancement-materials-v1',version=1,no_live_operations=True,sources=sources,
        definitions=rows,conditional_actions=actions,buff_definitions=buffs,addbuff_literals=literals,
        buff_references={k:sorted(v)for k,v in refs.items()},missing_literal_buff_ids=sorted(refs['ID']-set(map(int,buffs))),
        behavior_timings=timings,motion_metadata=motions,gaibang_plan=gaibang,numbered_combos=combos,
        group_enums={'CGT_NONE':0,'CGT_COMBO_ENTRY':1,'CGT_COMBO':2,'CGT_ACCUMULATE':3,
            'CGT_ACCUMULATE_ENTRY':4,'CGT_SWITCH':5,'CGT_MULTI_ENTRY':6,'CGT_MULTI':7,
            'CGT_NORMAL_ATTACK':8,'CGT_NORMAL_ATTACK_ENTRY':9,'CGT_SPEC_CHANNEL_ENTRY':10,
            'CGT_SPEC_CHANNEL':11,'CGT_RANDOM':12,'CGT_RANDOM_ENTRY':13},
        root_coverage=root_coverage,knack=groups,deco_enums=enums,
        differences=['No original server dispatch is inferred from child-vector membership.',
            'Animation/strike maximum is a conservative offline scheduling bound across retained attacker cases.',
            'AddBuff persistence literals are original operands; numeric time units remain unproved by the executor.',
            'Unknown Buff metadata has no inferred group/category; no ID-based numeric family synthesis.',
            'No ComboCut action was found in the325-row closure; it is not invented from castGroupParam.'])

if __name__=='__main__':
    data=build();OUT.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
    request=dict(schema='fixed-career-enhancement-missing-material-request-v1',no_live_operations=True,
        source=dict(path=str(OUT.relative_to(CORE)).replace('\\','/'),sha256=hashlib.sha256(OUT.read_bytes()).hexdigest()),
        behavior_ids=sorted({b for r in data['root_coverage']if not r['already_gaibang']for b in r['missing_behavior_timing']}),
        exact_buff_ids=data['missing_literal_buff_ids'],buff_group_references=data['buff_references']['Group'],
        restrictions=['Fixed original IDs only; no arbitrary caller IDs or addresses.',
            'Group references are not Buff IDs and must not be passed to an ID getter as a substitute.',
            'No capture is performed by this builder; owner must separately coordinate any bounded read.'])
    (OUT.parent/'career_enhancement_missing_requests.json').write_text(json.dumps(request,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(rows=len(data['definitions']),actions=len(data['conditional_actions']),buffs=len(data['buff_definitions']),
        missing_buff_ids=len(data['missing_literal_buff_ids']),timing_behaviors=len(data['behavior_timings'])),ensure_ascii=False))
