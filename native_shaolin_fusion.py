"""诛邪辟妄：真实付费阵法与施法共鸣；未捕获原服参数明确LOCAL。"""
from dataclasses import replace
import copy,json,math
from native_career_mechanic_state import profile_fingerprint
from native_career_target_registry import point,bind,within,selected

QISHA=11001810;POJUN=11001820;ROOTS=frozenset((QISHA,POJUN))
FIELD='zhuxie_field';MARK='zhuxie_source';LEAF=11006201
LOCAL_RULES=dict(seconds=6,radius_cm=500,resonance_multiplier=3,
    mingwang_stance='original Nu110100',king_multiplier=1.5,king_charge_seconds=.6)
POLICY=('LOCAL 金钟阵6秒/500cm固定阵心；阵内本人施放当前门派主动武学共鸣，排除融合自身/姿态/被动/通用，'
    '最多每秒一次，空目标也消费本次触发；大量伤害取原天王落击11006201数值3倍；'
    '明王按原怒僧110100解释，破军怒僧起手另带原天王落击数值1.5倍/0.6秒蓄力，仍开启阵与减寂灭11秒；'
    '没有恢复原明王身份或诸邪独立动作；不套原无我无妄免伤/周期伤害')


def selected_root(profile):
    f=profile.get('_fusion',{})
    return f.get('target')if f.get('effective_serial')and f.get('target')in ROOTS and f['target']in profile['skills']else None


def _key(root,flow,generation):return f'{root}:{generation}:{flow}'


def _inside(position,center):return position[3]==center[3]and math.dist(position[:3],center[:3])<=500


def evaluate(d,stance):
    c=d.context
    if d.event=='cast':
        if d.root in ROOTS:
            if selected_root(d.profile)!=d.root:raise ValueError('Actual selected learned Zhuxie required')
            d.set_status(FIELD,6,position=list(point(c['position'])),flow=c['flow'],generation=c['generation'],
                cast_key=_key(d.root,c['flow'],c['generation']),next=d.now,pulses=0,gathered=False,
                king=d.root==POJUN and stance=='nu',policy=POLICY)
            d.cooldown(11008005,delta_ms=-11000)
            if d.root==POJUN and stance=='nu':
                d.modify('zhuxie_king',1,operation='replace')
                d.action('control_immunity',target='self',seconds=.6,policy=POLICY)
            return
        field=d.status(FIELD)
        if not field or d.root in(11015001,11013600)or d.now<field['next']or not _inside(c['position'],field['position']):return
        d.own['statuses'][FIELD].update(next=d.now+1,pulses=field['pulses']+1)
        for target in c['hostiles']:
            if not _inside(target['position'],field['position']):continue
            d.action('followup_damage',source_root=field['source'],coefficient_from_root=field['source'],
                target=target['actor'],target_generation=target['generation'],multiplier=3,
                maximum_range_cm=10000,trigger_recursive=False,coefficient_policy=POLICY,
                **{MARK:field['cast_key']},pulse=field['pulses']+1,
                counter_receipt=field['cast_key']+':'+str(field['pulses']+1))
    elif d.event=='hit'and d.root==QISHA and c['ordinal']==1:
        field=d.status(FIELD)
        if not field or field['cast_key']!=_key(d.root,c['flow'],c['generation'])or field['gathered']:return
        d.own['statuses'][FIELD]['gathered']=True
        for target in c['hostiles']:
            if(target['target_is_player']is False and not target['control_immune']
                and _inside(target['position'],field['position'])):
                d.action('target_displacement_request',target=target['actor'],target_generation=target['generation'],
                    mode='pull_to_effect_center',maximum_range_cm=500,policy=POLICY,**{MARK:field['cast_key']})
    elif d.event=='before_damage':
        field=d.status(FIELD)
        if field and field['source']==QISHA and c.get('target_is_player')is True:
            d.modify('damage_multiplier',0,operation='multiply')
        if d.root==POJUN and field and field['king']and field['cast_key']==_key(d.root,c['flow'],c['generation']):
            d.modify('damage_multiplier',1.5,operation='multiply')


def _field(e,c,key):
    field=(e.state or{}).get('career_semantics',{}).get('6',{}).get('statuses',{}).get(FIELD)
    if(e.profile['id']!=6 or not field or field['cast_key']!=key or selected_root(e.profile)!=field['source']
        or e.scope!=tuple(c['scope'])or e.clock()>=field['until']):raise ValueError('Actual current Zhuxie field required')
    owner=e._career_cast_owner;cast=owner.casts.get((field['source'],field['flow']))
    if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
        or cast.get('entry_generation')!=field['generation']):raise ValueError('Actual paid Zhuxie cast required')
    scope=cast['entry_scope']
    if tuple(scope[k]for k in('actor','map_id','scene','instance'))!=e.scope:raise ValueError('Zhuxie cast scope changed')
    return field


def _action(e,a,c):
    field=_field(e,c,a[MARK]);owner=e._career_cast_owner
    if(not _inside(c['position'],field['position'])or c['now']<field['next']
        or a.get('pulse')!=field['pulses']+1 or c['generation']!=e.generation+1
        or c['event_id']!=f'cast:{c["root"]}:{c["flow"]}:{c["generation"]}'
        or c['root']not in e.profile['skills']or c['root']in ROOTS|{11015001,11013600}
        or a['source_root']!=field['source']or a.get('kind')!='followup_damage'
        or a.get('coefficient_from_root')!=field['source']or a.get('multiplier')!=3
        or a.get('trigger_recursive')is not False or a.get('coefficient_policy')!=POLICY):
        raise ValueError('Exact current Zhuxie cast resonance required')
    cast=owner.casts.get((c['root'],c['flow']))
    if not cast or cast.get('charged')is not False:raise ValueError('Zhuxie resonance needs current uncharged triggering cast')
    registry=bind(owner,e,c);target=selected(registry,a['target'])
    if target.generation!=a['target_generation']or not _inside(target.physical,field['position']):raise ValueError('Zhuxie actual target changed')
    return field


def coefficient(e,a,c,source):
    if MARK not in a:return None
    field=_action(e,a,c)
    from native_dungeon_damage import _raw_node,player_from_profile
    data=player_from_profile(e.profile,e.actor,position=c['position']).skill_catalog
    row=_raw_node(e.row(field['source']));donor=_raw_node(e.rows[LEAF])
    row.update(fields=copy.deepcopy(donor['fields']),has_logic=False,functions={},declared_subskills=[],
        selection=dict(distanceMin=0,distanceMax=500,range=500),source=POLICY)
    data['nodes'][str(source)]=row
    return source,None,source,True,data


def caster(e,a,c,value):
    if MARK not in a:return value
    field=_action(e,a,c)
    return replace(value,position=tuple(field['position']),attack_source_actor=0,adapter_notes=(*value.adapter_notes,POLICY))


def damage_values(owner,e,a,state,c,values):
    if MARK not in a:return values,{}
    from native_shaolin_team_source import own_status,damage_values as team_values
    own=own_status(e,state,c['now']);out=dict(values);meta={}
    if 11013600 in e.profile['skills']and 'shaolin_passive_scaling'not in c.get('existing_effects',()):
        current,maximum=c['powers'][9];stance=state['career_semantics']['6']['counters']['stance']
        if maximum:
            key='hit_add'if stance=='ya'else'crit_add'
            out[key]=out.get(key,0)+.1*((1-current/maximum)if stance=='ya'else current/maximum)
    if own:
        if own['qisha']:out['damage_multiplier']*=1.3
        if own['pojun']:out['external_attack_multiplier']=out.get('external_attack_multiplier',1)*1.1
        meta['zhuxie_wusheng_until']=own['until']
    facts=dict(c,target_is_player=False)
    out=team_values(owner,e,facts,out,state)
    if 'shaolin_team_damage_sources'in facts:meta['zhuxie_team_sources']=facts['shaolin_team_damage_sources']
    return out,meta


def validate_cast(e,cast):
    if e.profile['id']!=6:return
    old=cast.before_state or{};field=old.get('career_semantics',{}).get('6',{}).get('statuses',{}).get(FIELD)
    new=json.loads(cast.batch.after_namespace).get('6',{}).get('statuses',{}).get(FIELD)
    if field and new and field['cast_key']==new['cast_key']and new['pulses']>field['pulses']:
        current=_field(e,cast.mechanic_context,field['cast_key'])
        if not _inside(cast.mechanic_context['position'],current['position']):raise ValueError('Zhuxie caster left field before Store')


def validate_proposal(p):
    for q in p.quotes:
        d=q['damage_plan']
        if MARK in d:
            _field(p.controller,dict(scope=p.scope),d[MARK])
            if d.get('zhuxie_wusheng_until',float('inf'))<=p.controller.clock():raise ValueError('Zhuxie Wusheng expired before Store')
            if 'zhuxie_team_sources'in d:
                from native_shaolin_team_source import sources
                current=sources(p.owner,p.controller,dict(scope=p.scope,position=p.position,now=p.controller.clock()))
                if current!=d['zhuxie_team_sources']:raise ValueError('Zhuxie Wusheng team source changed before Store')


def adapt(e,plan,context,mechanic):
    if e.profile['id']!=6 or plan['spell']not in ROOTS:return plan
    out=copy.deepcopy(plan)
    if len(out['stages'])!=1 or out['stages'][0]['skill']!=plan['spell']:raise ValueError('Exact original Zhuxie root phase required')
    if mechanic.modifiers.get('zhuxie_king')==1:
        stage=out['stages'][0];stage.update(delay=600,hold=1.4,open_routine=3,
            default_routine=0x101,career_actual_phase_precast_required=False)
        stage['row']['words'][24:29]=e.rows[LEAF]['words'][24:29]
        stage['row']['selection'].update(distanceMin=0,distanceMax=500,range=500)
        stage['row']['_zhuxie_king']=dict(policy=POLICY,numeric_leaf=LEAF)
    return out


def select_targets(owner,e,packet,context,data):
    phase,row,registry,cast,origin=data
    if e.profile['id']!=6 or phase['root']not in ROOTS:return None
    from native_career_description_selection import _result
    field=_field(e,context,_key(phase['root'],phase['flow'],phase['generation']))
    targets=within(registry,field['position'],500)if row.get('_zhuxie_king')else()
    targets=[t for t in targets if registry.private or cast['generation_map'].get(t.actor)==t.generation]
    return _result(owner,e,packet,context,data,targets,tuple(field['position']),dict(shape='LOCAL_Zhuxie_circle',radius=500),policy=POLICY)


def phase_facts(e,facts):
    if e.profile['id']!=6 or facts['root']!=QISHA:return facts
    cast=e._career_cast_owner.casts[(QISHA,facts['flow'])]
    targets=[t for t in facts['hostiles']if facts['private']or cast['generation_map'].get(t['actor'])==t['generation']]
    return dict(facts,hostiles=targets,target_generation_map={t['actor']:t['generation']for t in targets})


def gather_center(authority,a):
    if MARK not in a:return None
    from native_career_target_motion import EffectAuthority
    import native_career_action_owner as actions
    if type(authority)is not EffectAuthority:raise ValueError('Zhuxie gather requires actual effect source')
    p=authority.source;actions.validate(p,cooldowns=p.owner.cooldowns)
    field=_field(p.controller,dict(scope=p.scope),a[MARK])
    if field['source']!=QISHA or a['mode']!='pull_to_effect_center':raise ValueError('Actual Qisha gather source required')
    return point(field['position'])
