"""寄魂摄魄七杀的原文约束与显式LOCAL缺参；破军保留真实玩家要求。"""
from dataclasses import dataclass
import copy,json,struct
from native_career_mechanic_state import profile_fingerprint

QISHA=17150001;POJUN=17150011;ROOTS=frozenset((QISHA,POJUN))
ENHANCED='jihun_enhanced';SLAYER='jihun_slayer';SECOND='jihun_second'
LOCAL_RULES=dict(slayer_seconds=15,burst_multiplier=10,shadow_cooldown_seconds=3)
POLICY=('LOCAL 灭敌时长沿强化15秒，狂蜂10层巨量伤害取当前原狂蜂10倍；'
    '二段初始一次，飞雀七杀实际非玩家命中后在灭敌剩余时间内刷新一次；影刺内部调息缺参数取3秒；'
    '起手/二段只执行原文增益/潜行，不扣旧子段生命伤害；不恢复原潜行未描述的1.5秒免伤；'
    '飞雀免耗同时解除50%资源门槛，仍由原费用拥有者决定实际零消耗；破军不接受NPC代替玩家')


def selected(profile):
    f=profile.get('_fusion',{})
    return f.get('target')if f.get('effective_serial')and f.get('target')in ROOTS and f['target']in profile['skills']else None


def cast_facts(owner,e,context):
    if e.profile['id']!=5:return context
    if context['root']==17104001 and e.data['entries'].get(17104001,{}).get('feique_ground'):
        from native_wudu_feique_ground import facts
        return facts(owner,e,context)
    if context['root']==17100001:
        from native_wudu_description_source import active_pojun_stealth
        request=owner.casts[(17100001,context['flow'])]['request']
        if active_pojun_stealth(e,context['now']):
            if request['selected_target_id']!=context.get('target') or not request['selected_target_id']:
                raise ValueError('影刺·破军需要本次施放选中的敌人')
            if request.get('wudu_replacement')==17109010:return dict(context,wudu_replacement=17109010)
        elif request.get('wudu_replacement')==17109010:raise ValueError('影刺·破军受理前潜行已结束')
        return context
    if context['root']==17101001:
        request=owner.casts[(17101001,context['flow'])]['request']
        if request.get('wudu_replacement')==17101009:
            from native_wudu_description_source import feique_pojun
            if not feique_pojun(e.profile):raise ValueError('爆魂诀受理前已经切换经脉')
            return dict(context,wudu_replacement=17101009)
        return context
    if context['root']!=QISHA:return context
    second=(e.state or{}).get('career_semantics',{}).get('5',{}).get('statuses',{}).get(SECOND)
    if second and second['root']==QISHA and context['now']<second['until']:return context
    from world_mob_combat import request_target
    target=request_target(owner.casts[(QISHA,context['flow'])]['request'])
    if target!=context.get('target'):raise ValueError('Jihun actual selected nonplayer request differs')
    return context


def cast(d):
    from native_wudu_mechanics import BASIC,KUANGFENG,_castkey
    c=d.context
    if d.root in ROOTS:
        if selected(d.profile)!=d.root:raise ValueError('Actual selected Jihun required')
        second=d.status(SECOND)
        if second and second['root']==d.root:
            d.remove_status(SECOND)
            d.action('owned_recast',skill=d.root,keep_server_cooldown=True,repeat_mana_cost=False)
            d.set_status('stealth',5,base_until=d.now+5,senses=0,ghost_until=d.now,fusion_source=d.root)
            d.action('stealth',active=True,seconds=5)
            return True
        if d.root==POJUN:
            raise ValueError('Jihun Pojun requires actual hostile-player producer;NPC not permitted')
        if not c.get('target')or c.get('target_is_player')is not False or c.get('distance',1001)>1000:
            raise ValueError('Jihun Qisha requires actual selected nonplayer within10m')
        d.set_status(ENHANCED,15,stacks=0)
        d.set_status(SLAYER,15)
        d.set_status(SECOND,15,root=d.root)
        return True
    if d.root==KUANGFENG:
        enhanced=d.status(ENHANCED)
        if enhanced and enhanced['stacks']==10 and c.get('target_is_player')is False:
            d.own['statuses'][ENHANCED]['stacks']=0
            d.set_status('jihun_burst:'+_castkey(c),5)
    stealth=d.status('stealth')
    if d.root==BASIC and stealth and stealth.get('fusion_source')==QISHA:
        if d.now<d.own['counters'].get('jihun_shadow_ready_at',0):raise ValueError('Jihun shadow current LOCAL cooldown')
        d.own['counters']['jihun_shadow_ready_at']=d.now+3
    return False


def before_damage(d):
    from native_wudu_mechanics import KUANGFENG,_castkey
    if d.status(ENHANCED)and d.context.get('target_is_player')is True:
        d.modify('damage_multiplier',0,operation='multiply')
    if d.status(SLAYER)and d.context.get('target_is_player')is False:
        d.modify('damage_multiplier',1.25,operation='multiply')
    if d.root==KUANGFENG and d.status('jihun_burst:'+_castkey(d.context)):
        d.modify('damage_multiplier',10,operation='multiply')


def soul_bonus(e,state,context):
    if e.profile['id']!=5 or selected(e.profile)!=QISHA:return None
    status=state.get('career_semantics',{}).get('5',{}).get('statuses',{}).get(SLAYER)
    return status['until']if status and context['now']<status['until']else None


def validate_derived(proposal):
    for quote in proposal.quotes:
        until=quote['damage_plan'].get('jihun_slayer_until')
        if until is not None and proposal.controller.clock()>=until:raise ValueError('Jihun derived source expired before Store')


def hit(d):
    from native_wudu_mechanics import BASIC,BLACK,FEIQUE,_castkey
    c=d.context
    if c.get('hit')is not True or c.get('damage',0)<=0 or c.get('target_is_player')is not False:return
    enhanced=d.status(ENHANCED)
    if enhanced and d.root in(BASIC,BLACK)and d.once('jihun_stack:'+_castkey(c)+':'+str(c['ordinal'])+':'+str(c['target'])):
        d.own['statuses'][ENHANCED]['stacks']=min(10,enhanced['stacks']+1)
    slayer=d.status(SLAYER)
    if slayer and d.root==FEIQUE and d.selected(19002200)and d.once('jihun_reset:'+_castkey(c)):
        d.set_status(SECOND,slayer['until']-d.now,root=QISHA)
        d.own['statuses'][SECOND]['source']=QISHA
        d.own['counters']['jihun_shadow_ready_at']=d.now


def pojun_shadow_row(row):
    row=copy.deepcopy(row)
    row['words'][24:29]=[6,252,*struct.unpack('<3I',struct.pack('<3f',2.163,2.23125,0))]
    row['selection'].update(method=0,modelType=1,distanceMax=700,range=0)
    row['behaviorID']=row['_wudu_pojun_shadow']=17109010
    return row


def adapt(e,plan,context,mechanic):
    if e.profile['id']!=5:return plan
    root=plan['spell'];out=copy.deepcopy(plan)
    if root in ROOTS:
        from native_career_sequence import _stage
        second=any(a['kind']=='owned_recast'for a in mechanic.actions)
        leaf={QISHA:(17150002,17150003),POJUN:(17150012,17150013)}[root][bool(second)]
        stage=_stage(e,root,leaf,hold=0,delay=0)
        stage['row']['words'][24:29]=[0]*5
        stage['row']['_jihun_support']=dict(root=root,original=e.row(leaf)['words'][24:29],policy=POLICY)
        stage.update(open_routine=0x101,default_routine=0x101,career_minimum_gap=0,career_actual_phase_precast_required=False)
        out['stages']=[stage];return out
    from native_wudu_mechanics import BASIC,_castkey
    own=json.loads(mechanic.after_namespace).get('5',{})if mechanic else{}
    shadow=own.get('statuses',{}).get('shadow_cast:'+_castkey(context))
    if root!=BASIC or not shadow:return plan
    stages=out['stages']
    if len(stages)!=1:raise ValueError('Actual Wudu manual basic stage required')
    if shadow.get('marker')==171113:
        stage=stages[0];stage['row']=pojun_shadow_row(stage['row'])
        stage['behavior']=stage['wire_skill']=17109010
        if context.get('wudu_replacement')==17109010:out['ack_spell']=17109010
        return out
    sources=[e.row(s)for s in(17100101,17100201,17100301)]
    if len({r['words'][24]for r in sources})!=1:raise ValueError('Original shadow damage types differ')
    f=lambda n:struct.unpack('<f',struct.pack('<I',n))[0]
    u=lambda n:struct.unpack('<I',struct.pack('<f',n))[0]
    words=[sources[0]['words'][24],sum(r['words'][25]for r in sources),
        u(sum(f(r['words'][26])for r in sources)),sources[0]['words'][27],u(sum(f(r['words'][28])for r in sources))]
    stages[0]['row']['words'][24:29]=words
    stages[0]['row']['_wudu_shadow_aggregate']=dict(sources=[r['id']for r in sources],
        policy='LOCAL current description original three base coefficients summed into one actual hit;original first type/param retained')
    return out


def free_feique(e,state,now):
    if e.profile['id']!=5 or selected(e.profile)!=QISHA:return False
    status=(state or{}).get('career_semantics',{}).get('5',{}).get('statuses',{}).get(SLAYER)
    return bool(status and status['source']==QISHA and now<status['until'])


def validate_cast(e,state,context):
    if e.profile['id']!=5:return
    if context['root']==17100001:
        stealth=(state or {}).get('career_semantics',{}).get('5',{}).get('statuses',{}).get('stealth')
        if stealth and stealth.get('marker')==171113 and context['now']<stealth['until']<=e.clock():
            raise ValueError('影刺·破军施放提交前潜行已结束')
    if selected(e.profile)!=QISHA:return
    own=(state or{}).get('career_semantics',{}).get('5',{}).get('statuses',{})
    relevant=(SLAYER,)if context['root']==17104001 else(ENHANCED,)if context['root']==17121901 else('stealth',)if context['root']==17100001 else()
    for tag in relevant:
        status=own.get(tag)
        if status and context['now']<status['until']<=e.clock():raise ValueError('Jihun cast source expired before Store')


def preserve_stealth(e,root):
    if e is None or selected(e.profile)!=root or root not in ROOTS:return False
    s=(e.state or{}).get('career_semantics',{}).get('5',{}).get('statuses',{}).get('stealth')
    return bool(s and s.get('fusion_source')==root and e.clock()<s['until'])


def common_plan(e,root,plan):
    # 通用武学沿原Entry付款，成功后Skills才清原marker；状态同样在该计划提交。
    if e.profile.get('_description_semantics_enabled')is not True or e.profile['id']!=5 or root not in e.common_entries:return plan
    statuses=plan['state'].get('career_semantics',{}).get('5',{}).get('statuses',{})
    from native_wudu_mechanics import ROLLS
    cancel_armor=root not in ROLLS and 'armor_until' in statuses.get('baohun_armed',{})
    if 'stealth' not in statuses and not cancel_armor:return plan
    out=copy.deepcopy(plan)
    active=out['state']['career_semantics']['5']['statuses']
    active.pop('stealth',None)
    if cancel_armor:del active['baohun_armed']
    return out


@dataclass(frozen=True)
class Marker:
    owner:object
    entry:object
    controller:object
    before:dict
    after:dict
    packets:tuple
    store:object


def prepare_marker(owner,e,commit):
    if e.profile['id']!=5 or selected(e.profile)not in ROOTS:return None
    from native_career_dedicated_bridge import _clone_wudu,_wudu_view,_sync_stealth
    original=owner.c.active[0].wudu_advanced;clone=_clone_wudu(original)
    packets=_sync_stealth(clone,original,commit.action.state,commit.cast.mechanic_context,[])
    if _wudu_view(clone)==_wudu_view(original):return None
    return Marker(owner,e,original,_wudu_view(original),_wudu_view(clone),tuple(packets),commit.store)


def install_marker(p):
    if p is None:return ()
    from native_career_dedicated_bridge import _wudu_view
    if p.owner.store.state is not p.store or _wudu_view(p.controller)!=p.before:raise ValueError('Jihun marker source changed before committed install')
    p.controller._buffs=copy.deepcopy(p.after['buffs']);p.controller._instance=p.after['instance']
    return p.packets
