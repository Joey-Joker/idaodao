"""Original metadata facts plus an explicitly offline sequential stage plan.

Pure saved-file generation only. No native/game calls, costs, damage commits,
movement paths, new permissions or production router changes.
"""
from pathlib import Path
import copy,hashlib,json,math,struct
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
CAPTURE='65b19ffb1e734b85860f414ad20e25c2_gaibang_phases.json'
POLICY='offline-gaibang-xp-source-order-animation-guard-v1'
GUARD=.15
CLASS_NAMES={0:'stAnimationBehavior',2:'stBuffBehavior',3:'stMoveBehavior',5:'stCurveBehavior',6:'stDashBehavior',
    11:'stSoundBehavior',13:'stEffectBehavior',22:'stDamageBehavior',29:'stCameraBehavior',35:'stHitUpBehavior',
    37:'stFadeInEffectBehavior',49:'stKeyEventBehavior',75:'stAdjustPosBehavior',76:'stAdjustDirBehavior',87:'stFullScreenMotionBlurBehavior'}

def describe(row):
    phases={}
    for element in row['elements']:
        phase=phases.setdefault(element['usage'],dict(usage=element['usage'],element_signatures=[],strikes=[],animations=[],event_types={},unparsed_events=[]))
        phase['element_signatures'].append(element['signature'])
        for group in element['groups']:
            for strike in group['strikes']:
                phase['strikes'].append(dict(group=group['name'],time=strike['time'],strike_type=strike['strike_type']))
                for case in strike['compact_cases']:
                    for event in case['events']:
                        typ=event['type'];phase['event_types'][str(typ)]=phase['event_types'].get(str(typ),0)+1
                        item=dict(group=group['name'],case_type=case['case_type'],type=typ,
                            class_name=CLASS_NAMES.get(typ,'unknown'),address=event['address'],raw_hex=event['raw_hex'])
                        if typ==0:
                            item.update(signature=event['signature'],enabled=event['enabled'],left_time=event['left_time'],
                                time=event['time'],end=event['left_time']+event['time'])
                            phase['animations'].append(item)
                        else:phase['unparsed_events'].append(item)
    for phase in phases.values():
        times=[x['time']for x in phase['strikes']]+[a['end']for a in phase['animations']if a['enabled']]
        if any(type(t)not in(int,float)or not math.isfinite(t)or t<0 for t in times):raise ValueError('Unusable original timing literal')
        phase['source_conservative_span_seconds']=max([0.,*times])
        phase['source_span_meaning']='Offline guard candidate from original raw strike time and Animation end;not a recovered complete clip or server impact time.'
        phase['loop_flags_status']='Not captured/decoded;no loop count inferred from duration or mSignature.'
    return phases

def build():
    source=HERE/CAPTURE;raw=source.read_bytes();capture=json.loads(raw);data=capture['phase_resources']
    if not(capture['capture_complete']is True and capture['stable']is True and capture['read_only']is True and
        capture['store_sha256_before']==capture['store_sha256_after']and data['stable']is True and
        not data['missing_behaviors']and data['truncated']is False):raise ValueError('Complete original phase capture required')
    evidence_raw=(HERE/'gaibang_xp_event_type_evidence.json').read_bytes();evidence=json.loads(evidence_raw)
    if evidence['source_capture_sha256']!=hashlib.sha256(raw).hexdigest():raise ValueError('Event RTTI source capture mismatch')
    for e in evidence['rows']:
        if e['rtti_name']!='.?AU'+CLASS_NAMES[e['type']]+'@@':raise ValueError('Original event class association changed')
    defs={r['id']:r for r in data['conditions']['rows']};root=defs[13400001]
    behavior={r['id']:r for r in data['behaviors']['rows']};described={bid:describe(r)for bid,r in behavior.items()}
    stages=[];offset=0.
    for ordinal,sid in enumerate(root['subSkills']['values'],1):
        row=defs[sid];phases=described[row['behaviorID']];default=phases.get(1)
        if default is None:raise ValueError('Original DEFAULT phase unavailable')
        cast_type=row['words'][21];cast_length=struct.unpack('<f',struct.pack('<I',row['words'][23]))[0]
        if cast_type==0 and cast_length==0:open_routine=default_routine=0x101;delay=0
        elif cast_type==2 and cast_length==1200 and 2 in phases:
            open_routine=0x21;default_routine=0x101;delay=int(cast_length)
        else:raise ValueError('Unreviewed original cast phase metadata')
        source_default=default['source_conservative_span_seconds']
        initial=phases.get(2,default)['source_conservative_span_seconds']if delay else 0.
        span=max(initial,delay/1000+source_default);duration=span+GUARD
        if not 0<duration<=15:raise ValueError('Unbounded source stage')
        f=struct.unpack_from('<iifff',bytes.fromhex(row['raw_hex']),0x60)
        damage=f[0]>0 and any(v>0 for v in (f[1],f[2],f[4]))
        selection=row['selection'];range_cm=selection['distanceMax']or selection['range']
        types={int(t)for p in phases.values()for t in p['event_types']};motion=bool(types&{3,5,6,75,76})
        stage=dict(ordinal=ordinal,skill_id=sid,behavior_id=row['behaviorID'],
            open_routine=open_routine,default_routine=default_routine,default_delay_ms=delay,
            open_is_default=delay==0,emit_open_once=True,do_not_duplicate_default_if_open_is_default=True,
            duration_seconds=duration,phase_duration_s=span,guard_seconds=GUARD,
            start_offset_seconds=offset,end_offset_seconds=offset+duration,damage=damage,range_cm=range_cm,
            requires_motionmetadata=motion,path_requirement_unknown=bool(types&{3,5,6}),
            known_unparsed_motion_types=sorted(types&{3,5,6,75,76}),
            unsafe_to_invent_motion_path=True,can_claim_complete_movement=False,
            source=dict(cast_type=cast_type,cast_length_ms=cast_length,selection=selection,
                cooldown_ms=row['cdLength'],gcd_lengths_ms_not_used=row['gcdLengths']['values'],
                phases=copy.deepcopy(phases),default_span_seconds=source_default,initial_span_seconds=initial,
                damage_fields=dict(zip(('type','flat','factor','param','gongli_factor'),f))),
            policy=dict(order='One stage per original vector position,explicit offline reconstruction.',
                impact='At accepted DEFAULT emission with fresh owned target/range check;exact original hit frame not recovered.',
                timing='max(original raw strike times,enabled Animation end) across groups,plus0.15s offline spacing guard;postpone starts DEFAULT after original castLength.',
                motion='The original15F resource handles local presentation;no invented path or endpoint.Original position/range authority must still reject unsafe hits.',
                cancellation='Cancel future phases on new incompatible action,interrupt,death,role/map/instance change;never replay an impact/charge.'))
        stages.append(stage);offset+=duration
    if len(stages)!=10:raise ValueError('Exact original ten-stage vector required')
    return dict(schema='offline-gaibang-xp-source-order-stage-plan-v1',policy=POLICY,read_only_source=True,
        original_server_scheduler_recovered=False,source=dict(path='static/combat/'+CAPTURE,
            sha256=hashlib.sha256(raw).hexdigest(),session=capture['session'],store_unchanged_sha256=capture['store_sha256_before'],
            event_rtti_evidence='static/combat/gaibang_xp_event_type_evidence.json',
            event_rtti_evidence_sha256=hashlib.sha256(evidence_raw).hexdigest(),
            timing_only_not_complete_motion=True),root_skill=13400001,
        stages=stages,stage_start_offsets_seconds=[r['start_offset_seconds']for r in stages],
        total_duration_seconds=offset,root_cooldown_ms=root['cdLength'],
        client_stage_sources=[dict(skill_id=r['id'],stage=r['client_lua_stage'],source=r['client_lua']['value'])for r in data['skill_tails']],
        differences=['Ten-child sequence and per-phase damage dispatch are approved offline reconstruction,not original server recovery.',
            'Extra0.15s guard and taking maximum across affected groups are conservative offline spacing policy.',
            'Original loop flags and non-Animation event parameters were not captured.',
            'No recovered VerticalMove event class appears here;Curve height/Dash vertical parameters remain unknown.',
            'Type87 is FullScreenMotionBlur,not VerticalMove.',
            'No GCD length is used as animation or phase duration.'],
        pending_original_parameters=dict(behavior134004='Nine type3 Move objects;no lengths/timings beyond vtables in capture.',
            behavior134006='One type5 Curve;length,height,dynamic flags/timing not captured.',
            behavior134007='One type6 Dash plus AdjustPos/Dir;dash type,target,refPos,range/vertical/timing not captured.'),
        path_requirement_claim='The mere presence of Move/Curve/Dash does not prove a pathless DEFAULT cannot animate. Exact native subtype/ref/endpoints are needed to claim required path or correct movement.')

if __name__=='__main__':
    d=build();(HERE/'gaibang_xp_stage_plan.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    print('stage offsets',d['stage_start_offsets_seconds'],'total',d['total_duration_seconds'])
