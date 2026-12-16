"""沧海天涯原文；缺失时长/旋转/神鹰参数使用明确授权LOCAL规则。"""
import copy,json,math
from native_career_mechanic_state import profile_fingerprint

QISHA=19300001;POJUN=19030510;ROOTS=frozenset((QISHA,POJUN));SPIN='tianya_spin'
EAGLE='tianya.eagle'
LOCAL_RULES=dict(qisha_seconds=15,eagle_interval_seconds=2,eagle_coefficient_root=19170201,
    spin_body_hits=8,spin_gap_seconds=.375,spin_radius_cm=500,finisher_length_cm=1000,
    finisher_width_cm=400,finisher_multiplier=3,received_attack_bonus=.2,spin_speed_multiplier=1.5,
    maximum_phase_seconds=4)
POLICY=('LOCAL 七杀沧海/神鹰15秒，协同每2秒一次，取实际已学鹰击19170201原数值；'
    '只由实际正伤害命中触发且不递归，不继承旧天将格反效果；'
    '破军原behavior19030510保留，8次375ms原天地风火19130201数值/500cm圆，末段原断中流19120001数值3倍/前方1000x400cm；'
    '转圈移速1.5倍，每次真实受击使末段额外提高20%，同一多目标末段共用计数；'
    '实际阶段4秒有限有效期，最后阶段或其他施法结束增速；原独立动画和碰撞未恢复')

def selected(profile):
    f=profile.get('_fusion',{})
    return f.get('target')if f.get('effective_serial')and f.get('target')in ROOTS and f['target']in profile['skills']else None

def paid_canghai(e,owner,state,scope):
    own=state.get('career_semantics',{}).get('8',{});s=own.get('statuses',{}).get('canghai')
    if not s or s['source']!=QISHA:return None
    if(selected(e.profile)!=QISHA or own['profile']!=profile_fingerprint(e.profile)or tuple(own['scope'])!=tuple(scope)
        or e.clock()>=s['until']or s['until']!=s['started']+15):raise ValueError('Current Tianya Qisha source required')
    cast=owner.casts.get((QISHA,s['flow']))
    if(not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
        or cast.get('entry_generation')!=s['generation']or tuple(cast['entry_scope'][k]for k in('actor','map_id','scene','instance'))!=tuple(scope)):
        raise ValueError('Actual paid Tianya Qisha required')
    return s,(s['flow'],s['generation'])

def cast(d):
    from native_shendao_mechanics import _control,_stat,_save,_key
    spin=d.status(SPIN)
    if spin and d.root!=POJUN:
        d.remove_status(SPIN);d.action('tianya_spin_end',source_root=POJUN,cast_key=spin['cast_key'])
    if d.root not in ROOTS:return False
    if selected(d.profile)!=d.root:raise ValueError('Actual selected Tianya root required')
    if d.root==QISHA:
        d.set_status('canghai',15,started=d.now,flow=d.context['flow'],generation=d.context['generation'],eagle_next=d.now)
        d.change(9,20);_control(d,area=True)
        d.action('control_immunity',target=d.actor,seconds=3.5)
        _stat(d,'canghai_stars',{'crit_damage_add':.1},15,party=True)
        d.action('buff_lease_request',target=d.actor,buff_id=19150002,milliseconds=15000,
            source='captured_original_canghai_marker',property_single_owner_required=True)
    else:
        d.set_status(SPIN,4,cast_key=_key(d),flow=d.context['flow'],generation=d.context['generation'],received=0)
        d.action('control_immunity',target=d.actor,until_sequence_end=True,cast_key=_key(d))
        _stat(d,'tianya_spin_speed',{'speed_multiplier':1.5},4)
    _save(d,branch='fusion_activation',accepted_at=d.now)
    return True

def before(d):
    stance=d.status('canghai')
    if stance and stance['source']==QISHA and d.context.get('target_is_player')is False:
        d.modify('damage_multiplier',1.2,operation='multiply')
    if d.root==POJUN:
        spin=d.status(SPIN)
        if not spin or spin['flow']!=d.context['flow']or spin['generation']!=d.context['generation']:
            raise ValueError('Actual finite Tianya spin required')
        if d.context['ordinal']==9:d.modify('damage_multiplier',3*(1+.2*spin['received']),operation='multiply')

def hit(d):
    c=d.context
    if c.get('hit')is not True or c.get('damage',0)<=0:return
    if d.root==POJUN and c['ordinal']<=8:
        d.action('control',target=c['target'],control='knockup',seconds=1)
    stance=d.status('canghai')
    if(stance and stance['source']==QISHA and c.get('target_is_player')is False and c.get('killed')is False
        and d.root not in ROOTS and d.now>=stance['eagle_next']):
        d.own['statuses']['canghai']['eagle_next']=d.now+2
        d.action('additional_hit_request',feature=EAGLE,coefficient_leaf=19170201,multiplier=1,
            fusion_flow=stance['flow'],fusion_generation=stance['generation'],local_policy=POLICY)

def incoming(d):
    spin=d.status(SPIN);c=d.context
    if spin and c.get('tianya_spin_alive')is True and c.get('hit')is True:
        if d.once('tianya_incoming:'+str(c['event_id'])):d.own['statuses'][SPIN]['received']+=1

def facts(owner,e,context):
    if e.profile['id']!=8:return context
    from native_career_event_read import values
    state,now,_=values(e,context)
    spin=(state or{}).get('career_semantics',{}).get('8',{}).get('statuses',{}).get(SPIN)
    if not spin:return context
    plan=(e.pending or{}).get('plan',{});paid=owner.casts.get((POJUN,spin['flow']))
    live=bool(selected(e.profile)==POJUN and now<spin['until']and paid and paid.get('charged')is True
        and paid.get('entry_controller')==id(e)and paid.get('entry_generation')==spin['generation']
        and(plan.get('spell'),plan.get('flow'),plan.get('generation'))==(POJUN,spin['flow'],spin['generation'])
        and e.generation==spin['generation'])
    return dict(context,tianya_spin_alive=live)

def tick(d):
    spin=d.status(SPIN)
    if spin and d.context.get('tianya_spin_alive')is False:
        d.remove_status(SPIN);d.action('tianya_spin_end',source_root=POJUN,cast_key=spin['cast_key'])

def eagle_spec(e,root,a):
    if e.profile['id']!=8 or a.get('feature')!=EAGLE:return None
    if(a['kind']!='additional_hit_request'or a.get('coefficient_leaf')!=19170201 or a.get('multiplier')!=1
        or a.get('local_policy')!=POLICY):raise ValueError('Tianya exact eagle numeric request required')
    source=paid_canghai(e,e._career_cast_owner,e.state,e.scope)
    if source is None or source[1]!=(a['fusion_flow'],a['fusion_generation']):raise ValueError('Tianya eagle source changed')
    return 19170201,1.

def validate_eagle(c):
    a=json.loads(c.request)
    if a.get('feature')==EAGLE:eagle_spec(c.controller,c.root,a)

def eagle_damage(e,a,context,values):
    key=a.get('additional_source_key')
    if not key:return values
    from native_career_additional_owner import _rows
    cap=_rows(e)[key];request=json.loads(cap.request)
    if e.profile['id']!=8 or selected(e.profile)!=QISHA:return values
    if request.get('feature')==EAGLE:eagle_spec(e,cap.root,request)
    elif paid_canghai(e,cap.owner,e.state,context['scope'])is None:return values
    out=dict(values);out['damage_multiplier']*=1.2
    if 19210001 in e.profile['skills']:out['external_attack_multiplier']=out.get('external_attack_multiplier',1)*1.1
    return out

def eagle_metadata(e,a):
    key=a.get('additional_source_key')
    if not key:return {}
    from native_career_additional_owner import _rows
    c=_rows(e)[key]
    if e.profile['id']!=8 or selected(e.profile)!=QISHA:return{}
    source=paid_canghai(e,c.owner,e.state,c.scope)
    return dict(tianya_eagle_cap=key,tianya_qisha_until=source[0]['until'])if source else{}

def validate_proposal(p):
    from native_career_additional_owner import _rows,_live
    for quote in p.quotes:
        key=quote['damage_plan'].get('tianya_eagle_cap')
        if key:
            _live(_rows(p.controller)[key])
            paid_canghai(p.controller,p.owner,p.controller.state,p.scope)

def adapt(e,plan,context):
    if e.profile['id']!=8 or plan['spell']not in ROOTS:return plan
    from native_career_sequence import _stage
    out=copy.deepcopy(plan);root=plan['spell']
    if root==QISHA:
        if len(out['stages'])!=1:raise ValueError('Original Tianya Qisha direct root required')
        out['stages'][0]['row']['_career_current_support_root']=QISHA
        out['stages'][0]['row']['_career_support_policy']='current Qisha activation no HP attack;original numeric retained as evidence'
    else:
        stages=[]
        for n in range(1,10):
            donor=19130201 if n<=8 else 19120001;donor_root=19130001 if n<=8 else donor
            row=e.rows[donor];st=_stage(e,root,root,hold=.375 if n<=8 else .3,delay=0)
            st['row']['words'][24:29]=copy.deepcopy(row['words'][24:29])
            st['row']['selection'].update(range=500 if n<=8 else 1000,distanceMax=500 if n<=8 else 1000)
            st['row']['_local_career_damage_source']=dict(root=donor_root,skill=donor,policy=POLICY)
            st['row']['_tianya_spin']=dict(ordinal=n,policy=POLICY)
            st.update(semantic_ordinal=n,career_minimum_gap=0,career_actual_phase_precast_required=False,
                open_routine=0x101,default_routine=0x101)
            stages.append(st)
        out['stages']=stages
    return out

def select_targets(owner,e,packet,context,data):
    phase,row,registry,cast,origin=data
    if e.profile['id']!=8 or phase['root']not in ROOTS:return None
    from native_career_description_selection import _result
    if phase['root']==QISHA:return _result(owner,e,packet,context,data,[],origin,dict(shape='Tianya_Qisha_support'),policy=POLICY)
    from native_career_target_registry import within
    last=phase['ordinal']==9;direction=cast['request']['caster_direction'];targets=[]
    for t in within(registry,origin,1000 if last else 500):
        if not registry.private and cast['generation_map'].get(t.actor)!=t.generation:continue
        if last:
            dx=t.physical[0]-origin[0];dy=t.physical[1]-origin[1]
            if not(0<=dx*math.cos(direction)+dy*math.sin(direction)<=1000
                and abs(-dx*math.sin(direction)+dy*math.cos(direction))<=200 and abs(t.physical[2]-origin[2])<=300):continue
        targets.append(t)
    return _result(owner,e,packet,context,data,targets,origin,dict(shape='Tianya_finisher_front'if last else'Tianya_spin_circle'),policy=POLICY)

def finish_phase(p):
    if p.controller.profile['id']!=8 or p.issued['root']!=POJUN or p.issued['ordinal']!=9:return
    s=p.builder.state['career_semantics']['8']['statuses'].pop(SPIN,None)
    if s:p.builder.actions.append(dict(kind='tianya_spin_end',source_root=POJUN,cast_key=s['cast_key']))

def effect(e,a,state,c):
    if a['kind']!='tianya_spin_end':return None
    if e.profile['id']!=8 or a['source_root']!=POJUN:raise ValueError('Actual Tianya spin ending required')
    leases=state['status']['career_effect_leases']
    for key,value in list(leases.items()):
        if value['source']==POJUN:del leases[key]
    return dict(kind=a['kind'],source_root=POJUN)

def common_plan(e,plan,context):
    if e.profile['id']!=8 or e.profile.get('_description_semantics_enabled')is not True:return plan
    own=plan['state'].get('career_semantics',{}).get('8',{})
    if SPIN not in own.get('statuses',{}):return plan
    out=copy.deepcopy(plan);out['state']['career_semantics']['8']['statuses'].pop(SPIN)
    leases=out['state']['status']['career_effect_leases']
    for key,value in list(leases.items()):
        if value['source']==POJUN:del leases[key]
    import native_career_speed_owner as speed
    if speed.KEY in out['state']['status']:
        proposal=speed.prepare(e._career_cast_owner,e,out['state'],context)
        speed.validate(proposal);out['state']=speed.merge_state(proposal,out['state'])
        out['packets'].extend(proposal.packets)
    return out
