"""Pure Wanxiang21-root contracts. Knack placeholder text is not a rule.

Only career_semantics['13']; no native/process/file/Store side effects. The
common owner supplies trusted party/target/phase/HP facts, validates all
recipient CAS, persists once, then installs namespace/actions. Missing numeric
values below are explicit human-authorized LOCAL policy, never original data.
"""
import math
from native_career_mechanic_state import Draft,profile_fingerprint
CAREER=13
BASIC=11160001;GUARD=11160101;POJUN=11160201;ZONG=11160301;QIAN=11160401
YONG=11160501;LIUYUN=11160601;NIJUN=11160701;DUN=11160801;GUAN=11160901
XP=11161001;CORE=11161101;DIANTAI=11161201;RANQING=11161301;BILUO=11161401
WARD=11161501;MOYUN=11161601;XUMO=11161801;FUXIN=11161901;STANCE=11170060;DASH=11163501
ROOTS=(BASIC,GUARD,POJUN,ZONG,QIAN,YONG,LIUYUN,NIJUN,DUN,GUAN,XP,CORE,
 DIANTAI,RANQING,BILUO,WARD,MOYUN,XUMO,FUXIN,STANCE,DASH,11163001,11163101)
HEAL=frozenset((DIANTAI,RANQING,BILUO,WARD,MOYUN,XUMO,FUXIN))
COMBAT=frozenset(ROOTS)-HEAL-{ZONG,STANCE,XP,11163001,11163101}
AIR=frozenset((ZONG,YONG,NIJUN,DUN,GUAN,DASH))
KNACK_FAMILIES=tuple(tuple(base+n*100 for n in(2,1,3))for base in(11411000,11412000,11413000,11414000,11415000,11416000))
POLICY='human-approved-wanxiang-description-pure-v1'
POLICY_VALUES=dict(control_seconds=2,retreat_cm=300,retreat_immunity_seconds='committed original timeline0..3.66667;status cap4',
 guard_seconds=3,guard_counter_strong_damage_multiplier=1.5,guard_counter_strong_determination_multiplier=1.5,
 guard_counter_damage_source=BASIC,guizhen_damage_source=POJUN,guizhen_damage_multiplier=2,
 guizhen_manual_seconds=3,guizhen_shenyun_cost=0,guizhen_cost_note='No cost in retained description;only FuXin explicitly consumes allShenyun',
 liuyun_first_seconds=1,liuyun_second_seconds=3,liuyun_guard_determination_multiplier=2,
 liuyun_core_extra_suppress_seconds=1,guan_followup_seconds=3,huidingli_seconds=5,
 huidingli_per_true_hit=5,elite_hp_percent=30,elite_wenmo=30,elite_xp=50,
 fuxin_seconds=20,fuxin_interpolation='point_count/4 times description20%or50%',
 diantai_base_heal_percent=10,diantai_giant_heal_percent=40,qinran_extra_heal_percent=5,
 ranqing_tick_hp_percent=1,ranqing_local_base_level=1,
 ranqing_rank_policy='LOCAL base1 plus current paid Fuxin points0..4;healing potency tiers,not recovered native ranks',
 biluo_seconds=4,biluo_tick_hp_percent=2,
 biluo_special_single_hp_percent=20,biluo_special_group_hp_percent=10,
 ward_channel_seconds=4,ward_stage_max_hp_percent=5,ward_initial_max_hp_percent=20,
 moyun_speed_multiplier=1.5,party_radius_cm=3000,area_radius_cm=500,
 conversion_policy='min20,floor(Mana/5),floor(missingWenmo));minimum5cost25,maximum20cost100 per actual1s tick',
 no_backlog=True,knack_policy='No gameplay invented from18placeholder strings;retain original selected scalar/operation owners;field72payload unresolved')

FEATURES=(
 ('stance.toggle',STANCE,'原150011治疗姿态/脱战切换','new'),
 ('stance.gates',STANCE,'战斗治疗技能明确门槛','new'),
 ('basic.chain',BASIC,'原三段编号系数','native_basic_attacks'),
 ('basic.area',BASIC,'前方群伤','new'),
 ('basic.wenmo',BASIC,'各实际命中段一次+10文墨','new'),
 ('guard.start',GUARD,'按神韵起手阶段/最多四式可信格挡','new'),
 ('guard.counter',GUARD,'真格挡飞墨25米/自动下一格挡式','new'),
 ('guard.strong',GUARD,'主动起手1秒内真格挡强化伤害定力','new'),
 ('guard.shenyun',GUARD,'实际飞墨命中+1神韵','new'),
 ('guard.mobility',GUARD,'真格挡刷新贯军/10秒直用流云二式且定力增强','new'),
 ('guard.guizhen',GUARD,'第四格反自动归真+一次有限手动归真','new'),
 ('guard.fourpoints',GUARD,'4点神韵起手替换归真','new'),
 ('pojun.area',POJUN,'原前方定力群伤','new'),
 ('pojun.wenmo',POJUN,'实际命中一次+25文墨','new'),
 ('zong.rush',ZONG,'原18米前冲与命中压制','new'),
 ('zong.consume',ZONG,'命中才耗50/伤害+20%/1神韵','new'),
 ('zong.air',ZONG,'明确低空可用','new'),
 ('zong.healing',ZONG,'治疗CD10秒/无文墨消耗/过程霸体穿人','new'),
 ('qian.area',QIAN,'前向多段群伤与压制','new'),
 ('qian.consume',QIAN,'施放50文墨换20%伤害/1神韵','new'),
 ('qian.core',QIAN,'乾坤100文墨/消耗增益翻倍','new'),
 ('yong.chain',YONG,'原五段单体编号伤害','native_entry_skills'),
 ('yong.target',YONG,'选中活目标才可用','new'),
 ('yong.control',YONG,'真实命中压制/低空','new'),
 ('yong.reset',YONG,'第五段命中刷新贯军','new'),
 ('liuyun.tick',LIUYUN,'第一式0.25秒原群伤调度替换','new'),
 ('liuyun.wenmo',LIUYUN,'每次第一式真伤害+3/第二式+20','new'),
 ('liuyun.second',LIUYUN,'有限二次输入不重复收费','new'),
 ('liuyun.core',LIUYUN,'乾坤二式伤害+20%/压制延长','new'),
 ('nijun.cleanse',NIJUN,'压制可用/解破定/1秒霸体','new'),
 ('nijun.launch',NIJUN,'实际群体击飞/低空','new'),
 ('huidingli.restore',NIJUN,'逆军/遁锋回定时攻击回复定力','new'),
 ('dun.retreat',DUN,'解控破定/固定后撤/免普通伤控/低空','new'),
 ('guan.rush',GUAN,'冲到真实目标身后回身/单体','new'),
 ('guan.second',GUAN,'一式真命中有限二式','new'),
 ('guan.execute',GUAN,'20%以下双倍必会心','new'),
 ('guan.elite',GUAN,'精英终结回血文墨杀意刷新CD','new'),
 ('guan.air',GUAN,'明确低空可用','new'),
 ('xp.damage',XP,'原500杀意与多段群伤','native_entry_skills'),
 ('core.resource',CORE,'立即50文墨1神韵/25秒每秒2文墨','new'),
 ('core.control',CORE,'周围击飞/2秒霸体','new'),
 ('diantai.cost',DIANTAI,'15文墨一次','new'),
 ('diantai.mark',DIANTAI,'自身与目标沁染30分钟/小队全局唯一标记','new'),
 ('diantai.extra',DIANTAI,'染青/碧落/万嶂施放额外治疗沁染','new'),
 ('diantai.fuxin',DIANTAI,'赴心点数提升标记额外治疗至20%','new'),
 ('diantai.enhanced',DIANTAI,'强化印记低50%受疗+30%/即刻巨疗','new'),
 ('ranqing.hot',RANQING,'友方每秒回血20秒','new'),
 ('ranqing.rank',RANQING,'本人更高等级已有染青延1秒否则替换','new'),
 ('ranqing.cost',RANQING,'10文墨一次','new'),
 ('ranqing.fuxin',RANQING,'赴心治疗增益最高50%','new'),
 ('ranqing.enhanced',RANQING,'强化全队染青/低50%立即兑现剩余治疗','new'),
 ('biluo.channel',BILUO,'群内持续治疗/有限引导','new'),
 ('biluo.special',BILUO,'引导可用特殊点苔单疗/染青群疗','new'),
 ('biluo.fuxin',BILUO,'赴心至50%/强化低50%再加50%','new'),
 ('biluo.defense',BILUO,'引导全程霸体/NPC伤害-50%','new'),
 ('biluo.cost',BILUO,'20文墨一次','new'),
 ('ward.initial',WARD,'起手全队5秒高盾','new'),
 ('ward.four',WARD,'分4次全队30秒盾','new'),
 ('ward.fuxin',WARD,'赴心护盾增益至50%','new'),
 ('ward.enhanced',WARD,'强化赴心立刻全部四盾','new'),
 ('ward.defense',WARD,'引导霸体/NPC伤害-50%','new'),
 ('ward.cost',WARD,'30文墨/抵扣原CostExtra已扣','new'),
 ('ward.absorb',WARD,'自盾有限容量/入伤纯报价后原子消耗','new'),
 ('moyun.retreat',MOYUN,'压制击飞可解控后闪','new'),
 ('moyun.speed',MOYUN,'原10秒移动加速','new'),
 ('xumo.convert',XUMO,'5秒上限100文墨/Mana25..100换5..20每秒','new'),
 ('fuxin.consume',FUXIN,'一次消费全部神韵/4点强化赴心','new'),
 ('dash.rush',DASH,'蓄力前方15米路径群伤/低空','new'))

# These are partial original material, not made-up meanings for placeholder text.
KNOWN_KNACK_SCALARS={11413200:((11160301,'cdLength',14000),(11163501,'range',2050),
 (11163501,'distanceMax',1900),(11163501,'cdLength',16000)),
 11413300:((11163501,'cdLength',30000),)}

def _key(c):return f"{c.get('root')}:{c.get('flow',0)}:{c.get('generation',0)}"
def _hit(c):return(c.get('hit')is True and type(c.get('damage'))is int and c['damage']>0 and type(c.get('target'))is int and c['target']>0 and type(c.get('killed'))is bool)
def _hostile(c):return(c.get('target_alive')is True and c.get('target_is_enemy')is True and type(c.get('target'))is int and c['target']>0 and type(c.get('target_generation'))is int and c['target_generation']>0)
def _action(d,root,kind,**kw):
 d.action(kind,**kw);d.actions[-1].update(source_root=root,trigger_root=d.root)
def _paid(d,index,amount):
 paid=d.context.get('paid_costs',{}).get(index,0)
 if type(paid)is not int or paid<0:raise ValueError('Invalid paid resource receipt')
 d.spend(index,max(0,amount-paid))
def _available(d,index):
 p=d.context.get('paid_costs',{}).get(index,0)
 if type(p)is not int or p<0:raise ValueError('Invalid resource receipt')
 return d.pair(index)[0]+p
def _cd(d,root):
 if root in d.profile.get('skills',()):
  d.cooldown(root,reset=True)
  if d.event=='incoming':d.actions[-1].update(source_root=GUARD,trigger_root=d.root)
def _control(d,mode,seconds=2):
 d.action('control',control=mode,target=d.context.get('target'),seconds=seconds,
  require_trusted_hostile=True,require_not_control_immune=True,native_animation_verified=False)
def _party(d):
 if d.context.get('party_authorized')is not True:return []
 return _valid_friends(d,d.context.get('trusted_party',()),party=True)
def _valid_friends(d,rows,party=False):
 out=[];seen=set()
 for p in rows:
  if type(p)is not dict or p.get('is_party'if party else'is_friendly')is not True:continue
  a=p.get('actor');hp=p.get('hp');dist=p.get('distance_cm')
  if type(a)is not int or a<=0 or a in seen or tuple(p.get('scope',()))!=(a,*d.scope[1:]):continue
  if type(hp)not in(tuple,list)or len(hp)!=2 or any(type(x)is not int for x in hp)or not 0<hp[0]<=hp[1]:continue
  if p.get('alive')is not True or type(p.get('generation'))is not int or p['generation']<=0:continue
  if type(dist)not in(int,float)or not math.isfinite(dist)or not 0<=dist<=3000:continue
  seen.add(a);out.append(dict(p,hp=tuple(hp)))
 return out
def _target(d,party=False):
 rows=_party(d)
 if not party and d.context.get('friendly_authorized')is True:rows+=_valid_friends(d,d.context.get('trusted_friends',()))
 return next((p for p in rows if p['actor']==d.context.get('target')),None)
def _self(d):return dict(actor=d.actor,hp=d.pair(0),generation=d.context.get('actor_generation',1))
def _claim(d,mark):
 if any(a['kind']=='party_mark_replace'and a.get('party_id')==mark['party_id']and a.get('target')==mark['target']for a in d.actions):return True
 q=d.context.get('qinran_claim')
 if not(type(q)is dict and q.get('source_actor')==d.actor and q.get('party_id')==mark['party_id']and q.get('target')==mark['target']and q.get('target_generation')==mark['target_generation']and type(q.get('claim_serial'))is int and q['claim_serial']>0):return False
 if not getattr(d,'_qinran_claim_used',False):
  d.action('require_party_mark_claim',**q);d._qinran_claim_used=True
 return True
def _heal(d,root,p,percent,multiplier=1):
 if not p:return 0
 if p['actor']==d.actor:p=_self(d)
 if p['hp'][0]>=p['hp'][1]:return 0
 amount=d.context.get('original_heal_amount')
 if amount is not None and(type(amount)is not int or amount<0):raise ValueError('Invalid original heal quote')
 amount=math.floor((amount if amount is not None else p['hp'][1]*percent/100)*multiplier)
 imprint=d.status('qinran')
 if(imprint and imprint['enhanced']and p['hp'][0]*2<p['hp'][1]and p['actor']in(imprint['target'],d.actor)and _claim(d,imprint)
    and(p['actor']==d.actor or d.context.get('actual_wanxiang_team_owner')is not True)):amount=math.floor(amount*1.3)
 if amount<=0:return 0
 if p['actor']==d.actor:return d.change(0,amount)
 delivered=amount if d.context.get('actual_wanxiang_team_owner')is True else min(p['hp'][1]-p['hp'][0],amount)
 _action(d,root,'heal_target',target=p['actor'],expected_hp=list(p['hp']),amount=delivered,
  target_generation=p['generation'],require_authenticated_friend=True,require_same_scope=True,require_range_revalidation=True)
 return min(p['hp'][1]-p['hp'][0],amount)
def _fuxin(d,max_bonus):
 f=d.status('fuxin');return(1+max_bonus*f['points']/4 if f else 1,bool(f and f['enhanced']))
def _qinran_extra(d,root):
 mark=d.status('qinran')
 if not mark or not _claim(d,mark):return
 for p in [_self(d),*([x for x in _party(d)if x['actor']==mark['target']and x['generation']==mark['target_generation']and x['actor']!=d.actor])]:
  _heal(d,root,p,5,1+mark['bonus'])
 d.handled.add('diantai.extra')
def _shield(d,p,amount,seconds,tag,source_root=WARD):
 if amount<=0:return
 if p['actor']==d.actor:
  d.set_status('shield:'+tag,seconds,capacity=amount,shield_tag=tag)
  _action(d,source_root,'shield_visual',target=d.actor,amount=amount,duration=seconds,tag=tag,
   absorption_owner='career_semantics13',no_second_absorption_pool=True)
 else:_action(d,source_root,'shield_target',target=p['actor'],expected_hp=list(p['hp']),target_generation=p['generation'],
  amount=amount,duration=seconds,tag=tag,source_actor=d.actor,require_authenticated_party=True,require_same_scope=True)
def _ward_stage(d,multiplier,stage,receipt):
 for p in _party(d):_shield(d,p,math.floor(p['hp'][1]*.05*multiplier),30,receipt+':'+str(stage)+':'+str(p['actor']))
 d.handled.add('ward.four')
def _followup(d,tag,root,seconds=3):
 d.set_status(tag,seconds,target=d.context.get('target'),target_generation=d.context.get('target_generation'))
def _second(d,tag):
 s=d.status(tag+':'+_key(d.context));return bool(s)
def _area(d,feature):
 d.action('attack_shape',shape='original_front_or_circle',fallback_radius_cm=500,
  require_trusted_registry=True,replace_target_set=True,no_extra_damage=True);d.handled.add(feature)

def evaluate(event,profile,state,context):
 if profile.get('id')!=13:return None
 if event not in('cast','hit','incoming','tick','before_damage','reset'):raise ValueError('Unknown Wanxiang event')
 c=dict(context)
 if event=='tick'and not c.get('event_id'):c['event_id']='tick:'+str(math.floor(c['now']*1000))
 d=Draft(event,profile,state,c)
 if d.own.get('scope')!=list(d.scope):d.own.clear();d.own.update(statuses={},once=[],counters={},scope=list(d.scope));d.duplicate=False
 if d.duplicate:return d.finish()
 for family in KNACK_FAMILIES:
  if sum(d.selected(g)for g in family)>1:raise ValueError('Exclusive Wanxiang forms')
 if event=='reset'or(event=='tick'and d.pair(0)[0]==0):
  d.own['statuses'].clear();d.own['counters'].clear();d.action('revoke_owned_effects',namespace='wanxiang');return d.finish()
 if event in('hit','incoming','before_damage')and d.pair(0)[0]==0:return d.finish()
 root=d.root;now=d.now;counts=d.own['counters'];healing=counts.setdefault('healing_stance',c.get('native_healing_stance')is True)
 if event=='cast':
  if c.get('accepted')is not True:return d.finish()
  if d.pair(0)[0]==0:raise ValueError('Dead actor cannot cast')
  if root not in ROOTS or root not in profile.get('skills',()):raise ValueError('Root not learned')
  if not d.once('cast:'+_key(c)):return d.finish()
  if root in HEAL and not healing:raise ValueError('Healing stance required')
  if root in COMBAT and healing:raise ValueError('Combat stance required')
  d.handled.add('stance.gates')
  for tag,source in(('biluo',BILUO),('ward_channel',WARD),('xumo',XUMO)):
   if d.status(tag)and not(tag=='biluo'and(root in(DIANTAI,RANQING)or d.status(tag).get('fusion'))):
    d.remove_status(tag);_action(d,source,'interrupt_channel',reason='accepted_new_skill')
  if root==STANCE:
   if c.get('battle')is not False:raise ValueError('Original stance switch requires proved out-of-battle')
   counts['healing_stance']=not healing
   d.action('stance',native_buff=150011,operation='remove'if healing else'set',
    stance='combat'if healing else'healing',replace_legacy_toggle=True);d.handled.add('stance.toggle')
  if root in AIR and c.get('low_airborne')is True:d.modify('allow_low_airborne',1,operation='replace');d.handled.add({ZONG:'zong.air',YONG:'yong.control',NIJUN:'nijun.launch',DUN:'dun.retreat',GUAN:'guan.air',DASH:'dash.rush'}[root])
  if root in(YONG,GUAN)and not _hostile(c):raise ValueError('Selected living enemy required')
  if root==YONG:d.handled.add('yong.target')
  if root in(ZONG,DASH):
   d.action('movement',mode='rush_forward',distance_cm=1800 if root==ZONG else 1500,
    direction='owner_facing',require_terrain_validation=True,native_motion_if_available=True,no_second_displacement=True,
    bypass_target_collision=bool(root==ZONG and healing))
   d.handled.add('zong.rush'if root==ZONG else'dash.rush')
   if root==ZONG and healing:
    d.action('set_cooldown',skill=ZONG,total_ms=10000);d.set_status('zong_armor',1)
    d.action('superarmor_request',seconds=1,feature='zong.healing_armor')
    d.handled.add('zong.healing')
  if root in(NIJUN,DUN,MOYUN):
   d.action('cleanse',target=d.actor,control=True,broken_determination=True,usable_while_suppressed=True,
    usable_while_launched=root==MOYUN);d.modify('allow_while_suppressed',1,operation='replace')
   if root==MOYUN:d.modify('allow_while_launched',1,operation='replace')
   if root!=NIJUN:
    d.action('movement',mode='retreat',distance_cm=300,direction='negative_owner_facing',
     require_terrain_validation=True,native_motion_if_available=True,no_second_displacement=True)
   if root==NIJUN:d.set_status('nijun_armor',1);d.action('superarmor_request',seconds=1,feature='nijun.armor');d.handled.add('nijun.cleanse')
   if root==DUN:d.set_status('retreat_immunity',4);d.handled.add('dun.retreat')
   if root in(NIJUN,DUN):d.set_status('huidingli',5);d.handled.add('huidingli.restore')
   if root==MOYUN:
    d.action('stat_lease',tag='moyun_speed',duration=10,speed_multiplier=1.5)
    d.handled.update(('moyun.retreat','moyun.speed'))
  if root==CORE:
   if 'wanxiang_core_resources'not in c.get('existing_effects',()):d.change(9,50);d.change(10,1)
   d.set_status('qiankun',25.251,next_tick=now+1,end_at=now+25);d.set_status('core_armor',2)
   d.action('superarmor_request',seconds=2,feature='core.armor')
   d.action('control_area',control='launch',seconds=2,radius_cm=500,require_trusted_registry=True,native_animation_verified=False)
   d.handled.update(('core.resource','core.control'))
  if root==QIAN:
   available=_available(d,9);cost=100 if d.status('qiankun')and now<d.status('qiankun')['end_at']and available>=100 else 50 if available>=50 else 0
   if cost:
    _paid(d,9,cost)
    if 'wanxiang_resource_to_shenyun'not in c.get('existing_effects',()):d.change(10,cost//50)
    d.set_status('qian_boost:'+_key(c),3,multiplier=1+.2*cost/50)
    d.handled.add('qian.consume'if cost==50 else'qian.core')
  if root in(LIUYUN,GUAN):
   tag='liuyun_second'if root==LIUYUN else'guan_second';second=d.remove_status(tag)
   if second:
    if root==LIUYUN:d.remove_status('liuyun_first')
    if root==GUAN and(c.get('target')!=second['target']or c.get('target_generation')!=second['target_generation']):raise ValueError('Followup target changed')
    d.set_status(tag+':'+_key(c),2,guard_bonus=second.get('guard_bonus',False))
    d.action('entry_branch',stage='second',reuse_root_cd=True,charge_again=False,
     original_child=11160604 if root==LIUYUN else 11160903)
    d.handled.add('liuyun.second'if root==LIUYUN else'guan.second')
   else:
    if c.get('requested_stage')=='second':raise ValueError('Followup window closed')
    if root==LIUYUN:
     _followup(d,tag,root);d.set_status('liuyun_first',1.001,next_tick=now+.25,end_at=now+1,receipt=_key(c))
     d.handled.update(('liuyun.tick','liuyun.second'))
    else:
     d.action('movement',mode='behind_trusted_target',target=c['target'],stop_distance_cm=150,
      face_target_after=True,require_terrain_validation=True,require_trusted_registry=True)
     d.handled.add('guan.rush')
  if root==GUARD:
   manual=d.remove_status('guizhen_manual');points=d.pair(10)[0]
   if manual or points>=4:
    d.action('entry_branch',stage='guizhen',reuse_root_cd=bool(manual),charge_again=False if manual else True)
    d.action('followup_damage',coefficient_from_root=POJUN,multiplier=2,
     trigger_recursive=False,use_current_trusted_strike_set=True,policy='LOCAL source coefficient;nativeGuiZhen row absent')
    d.handled.add('guard.guizhen'if manual else'guard.fourpoints')
   else:
    d.set_status('guard',3,stage=min(4,points+1),active_at=now)
    d.handled.add('guard.start')
  if root==FUXIN:
   points=d.pair(10)[0];d.spend(10,points);d.set_status('fuxin',20,points=points,enhanced=points>=4)
   d.handled.add('fuxin.consume')
  if root in(DIANTAI,RANQING,BILUO,WARD):d.modify('replace_builtin_heal',1,operation='replace')
  if root==DIANTAI:
   channel=d.status('biluo')
   if channel:
    _heal(d,DIANTAI,_target(d,party=True),20);d.handled.add('biluo.special')
   else:
    p=_target(d,party=True)
    if p is None or not d.context.get('party_id'):raise ValueError('Actual party target and ID required')
    _paid(d,9,15);mult,enhanced=_fuxin(d,.2)
    d.set_status('qinran',1800,target=p['actor'],target_generation=p['generation'],bonus=mult-1,enhanced=enhanced,party_id=c['party_id'])
    d.action('party_mark_replace',party_id=c['party_id'],tag='qinran',target=p['actor'],
     source_actor=d.actor,duration=1800,include_self=True,require_atomic_party_unique_claim=True,
     target_generation=p['generation'],healing_received_below_hp_ratio=.5,
     healing_received_multiplier=1.3 if enhanced else 1)
    _heal(d,DIANTAI,p,40 if enhanced else 10)
    d.handled.update(('diantai.cost','diantai.mark'))
    if mult>1:d.handled.add('diantai.fuxin')
    if enhanced:d.handled.add('diantai.enhanced')
  if root==RANQING:
   if d.status('biluo'):_group_heal(d,RANQING,10);d.handled.add('biluo.special')
   else:
    p=_target(d)
    if p is None:raise ValueError('Actual friendly Rain target required')
    _paid(d,9,10);mult,enhanced=_fuxin(d,.5);rows=_party(d)if enhanced else[p]
    fuxin=d.status('fuxin');level=POLICY_VALUES['ranqing_local_base_level']+(fuxin['points']if fuxin else 0)
    for p in rows:
     tag='ranqing:'+str(p['actor']);old=d.status(tag)
     if old and now<old['end_at']and old['target_generation']==p['generation']and old['rank']>level:
      old['until']+=1;old['end_at']+=1;old['ticks_left']+=1;d.own['statuses'][tag]=old;d.handled.add('ranqing.rank')
     else:d.set_status(tag,20.251,target=p['actor'],target_generation=p['generation'],next_tick=now+1,end_at=now+20,ticks_left=20,rank=level,multiplier=mult,enhanced=enhanced,receipt=_key(c))
     hot=d.own['statuses'][tag]
     if hot['enhanced']and p['hp'][0]*2<p['hp'][1]:
      _heal(d,RANQING,p,hot['ticks_left'],hot['multiplier']);d.remove_status(tag)
    d.handled.update(('ranqing.hot','ranqing.cost'))
    if mult>1:d.handled.add('ranqing.fuxin')
    if enhanced:d.handled.add('ranqing.enhanced')
   _qinran_extra(d,RANQING)
  if root in(BILUO,WARD):
   cost=20 if root==BILUO else 30;_paid(d,9,cost);mult,enhanced=_fuxin(d,.5)
   d.set_status('biluo'if root==BILUO else'ward_channel',4.251,next_tick=now+1,end_at=now+4,multiplier=mult,enhanced=enhanced,stage=0,receipt=_key(c))
   d.action('superarmor_request',seconds=4,feature='wanxiang.channel_armor')
   d.handled.add('biluo.cost'if root==BILUO else'ward.cost')
   d.handled.add('biluo.channel'if root==BILUO else'ward.four')
   if mult>1:d.handled.add('biluo.fuxin'if root==BILUO else'ward.fuxin')
   if root==WARD:
    d.modify('replace_builtin_ward',1,operation='replace')
    for p in _party(d):_shield(d,p,math.floor(p['hp'][1]*.2*mult),5,_key(c)+':initial:'+str(p['actor']))
    d.handled.add('ward.initial')
    if enhanced:
     for i in range(4):_ward_stage(d,mult,i+1,_key(c))
     d.own['statuses']['ward_channel']['stage']=4;d.handled.add('ward.enhanced')
   _qinran_extra(d,root)
  if root==XUMO:d.set_status('xumo',5.251,next_tick=now+1,end_at=now+5,total=0);d.handled.add('xumo.convert')
  from native_wanxiang_fusion import cast as fusion_cast
  fusion_cast(d,healing)
  for gid,values in KNOWN_KNACK_SCALARS.items():
   if d.selected(gid)and any(sid==root for sid,k,v in values):
    d.action('delegate',owner='native_knack_semantics',operation='retain_composed_original_row_overlay',
     group=gid,verified_scalars=[list(x)for x in values if x[0]==root],apply_twice=False,
     unsupported_fields_not_implemented=True)
  if root==DASH and d.selected(11413300):
   d.action('delegate',owner='native_entry_precast',operation='ChangeSkillBehavior',
    behavior=11160308,stage='ST_DEFAULT',physical_row=11413301,apply_twice=False)
 elif event=='before_damage':
  buff=d.status('wanxiang_guard_pojun_damage')
  if buff:
   if(d.selected(11414300)and buff.get('profile')==profile_fingerprint(profile)
      and buff.get('scope')==list(d.scope)):
    d.modify('damage_multiplier',buff['multiplier'],operation='multiply')
    d.handled.add('guard.pojun_fifth_player_damage')
   else:d.remove_status('wanxiang_guard_pojun_damage')
  from native_wanxiang_fusion import before as fusion_before
  fusion_before(d)
  if root in(BASIC,POJUN,QIAN,LIUYUN,DASH):_area(d,{BASIC:'basic.area',POJUN:'pojun.area',QIAN:'qian.area',LIUYUN:'liuyun.tick',DASH:'dash.rush'}[root])
  if root==ZONG and not healing and _available(d,9)>=50:
   d.modify('damage_multiplier',1.2,operation='multiply');d.set_status('zong_boost:'+_key(c),2);d.handled.add('zong.consume')
  if root==QIAN:
   b=d.status('qian_boost:'+_key(c))
   if b and 'wanxiang_wenmo_enhance'not in c.get('existing_effects',()):d.modify('damage_multiplier',b['multiplier'],operation='multiply')
  if root==LIUYUN and _second(d,'liuyun_second'):
   if d.status('qiankun')and now<d.status('qiankun')['end_at']:d.modify('damage_multiplier',1.2,operation='multiply');d.handled.add('liuyun.core')
   second=d.status('liuyun_second:'+_key(c))
   if second['guard_bonus']:d.modify('determination_multiplier',2,operation='multiply')
  if root==GUAN:
   hp=c.get('target_hp_before')
   if type(hp)in(tuple,list)and len(hp)==2 and all(type(x)is int for x in hp)and hp[1]>0 and 0<hp[0]*5<=hp[1]:
    if 'wanxiang_blood_execute'not in c.get('existing_effects',()):
     d.modify('damage_multiplier',2,operation='multiply');d.modify('force_crit',1,operation='replace')
    d.handled.add('guan.execute')
 elif event=='hit'and _hit(c):
  if not d.once(f"hit:{_key(c)}:{c.get('phase')}:{c.get('ordinal')}:{c['target']}"):return d.finish()
  phase=c.get('phase')
  if root==BASIC and phase in(11160002,11160003,11160004)and d.once('basic_resource:'+_key(c)+':'+str(phase)):
   if 'wanxiang_hit_resource'not in c.get('existing_effects',()):d.change(9,10)
   d.handled.add('basic.wenmo')
  if root==POJUN and d.once('pojun_resource:'+_key(c)):
   if 'wanxiang_hit_resource'not in c.get('existing_effects',()):d.change(9,25)
   d.handled.add('pojun.wenmo')
  if root==ZONG:
   _control(d,'suppress');d.handled.add('zong.rush')
   if not healing and d.status('zong_boost:'+_key(c))and d.once('zong_consume:'+_key(c)):
    _paid(d,9,50);d.change(10,1);d.handled.add('zong.consume')
  if root in(QIAN,YONG):_control(d,'suppress');d.handled.add('qian.area'if root==QIAN else'yong.control')
  if root==YONG and phase==11160506 and d.once('yong_reset:'+_key(c)):_cd(d,GUAN);d.handled.add('yong.reset')
  if root==LIUYUN:
   second=_second(d,'liuyun_second');gain=20 if second else 3
   if d.once(f'liuyun_resource:{_key(c)}:{phase}:{c.get("ordinal")}'):d.change(9,gain);d.handled.add('liuyun.wenmo')
   if second:
    core=bool(d.status('qiankun')and now<d.status('qiankun')['end_at'])
    _control(d,'suppress',3 if core else 2)
    if core:d.handled.add('liuyun.core')
  if root==NIJUN:_control(d,'launch');d.handled.add('nijun.launch')
  if d.status('huidingli'):d.change(3,5);d.handled.add('huidingli.restore')
  if root==GUAN:
   if not _second(d,'guan_second'):_followup(d,'guan_second',GUAN);d.handled.add('guan.second')
   if c['killed']and c.get('target_is_elite')is True and d.once('guan_elite:'+_key(c)):
    if 'wanxiang_blood_elite'not in c.get('existing_effects',()):d.heal(30);d.change(9,30);d.change(4,50);_cd(d,GUAN)
    d.handled.add('guan.elite')
  if root==GUARD:
   tag='counter_issued:'+str(c.get('counter_receipt'));counter=d.status(tag)
   distance=c.get('distance_cm')
   if counter and counter['receipt']==c.get('counter_receipt')and _hostile(c)and c['target']==counter['target']and c['target_generation']==counter['target_generation']and type(distance)in(int,float)and math.isfinite(distance)and 0<=distance<=2500:
    d.change(10,1);d.remove_status(tag);d.handled.add('guard.shenyun')
  from native_wanxiang_fusion import hit as fusion_hit
  fusion_hit(d)
 elif event=='incoming':
  if d.status('retreat_immunity')and c.get('wanxiang_retreat_motion_active',True):
   if c.get('incoming_ordinary')is True:d.modify('incoming_damage_multiplier',0,operation='replace')
   if c.get('incoming_control_ordinary')is True:d.modify('immune_control',1,operation='replace')
   d.handled.add('dun.retreat')
  if(any(d.status(k)for k in('nijun_armor','core_armor','zong_armor'))or any(d.status(k)and not d.status(k).get('fusion')and now<d.status(k)['end_at']for k in('biluo','ward_channel')))and c.get('incoming_control_ordinary')is True:d.modify('immune_control',1,operation='replace')
  for tag,feature in(('biluo','biluo.defense'),('ward_channel','ward.defense')):
   if d.status(tag)and now<d.status(tag)['end_at']:
    if c.get('attacker_is_player')is False:d.modify('incoming_damage_multiplier',.5,operation='multiply')
    d.handled.add(feature)
  guard=d.status('guard')
  if guard and c.get('incoming_unblockable')is not True and c.get('incoming_is_attack')is True and c.get('attacker_is_enemy')is True and type(c.get('attacker'))is int and c['attacker']>0 and c['attacker']!=d.actor and type(c.get('attacker_generation'))is int and c['attacker_generation']>0 and(c.get('incoming_front')is True or c.get('block_success')is True):
   d.modify('force_block',1,operation='replace');d.modify('incoming_damage_multiplier',0,operation='replace')
   strong=now-guard['active_at']<=1;receipt=d.key
   _action(d,GUARD,'counter_attack',target=c['attacker'],maximum_range_cm=2500,
    coefficient_from_root=BASIC,multiplier=1.5 if strong else 1,
    determination_multiplier=1.5 if strong else 1,trigger_recursive=False,counter_receipt=receipt)
   d.set_status('counter_issued:'+receipt,3,receipt=receipt,target=c['attacker'],target_generation=c['attacker_generation'])
   _cd(d,GUAN);d.set_status('liuyun_second',10,guard_bonus=True)
   d.handled.update(('guard.counter','guard.mobility'))
   if strong:d.handled.add('guard.strong')
   if guard['stage']<4:d.set_status('guard',3,stage=guard['stage']+1,active_at=-999999)
   else:
    d.remove_status('guard');d.set_status('guizhen_manual',3)
    _action(d,GUARD,'followup_damage',coefficient_from_root=POJUN,multiplier=2,
     trigger_recursive=False,use_current_trusted_strike_set=True,policy='LOCAL GuiZhen fallback')
    d.handled.add('guard.guizhen')
  incoming=c.get('incoming_damage')
  if type(incoming)is int and incoming>=0 and 'wanxiang_shields'not in c.get('existing_effects',()):
   remaining=math.floor(incoming*d.modifiers.get('incoming_damage_multiplier',1));before=remaining
   for tag,shield in sorted(d.own['statuses'].items(),key=lambda kv:kv[1]['until']):
    if not tag.startswith('shield:')or remaining<=0:continue
    take=min(remaining,shield['capacity']);remaining-=take
    if take==shield['capacity']:d.remove_status(tag)
    else:d.own['statuses'][tag]['capacity']-=take
   if remaining<before:d.modify('incoming_damage_override',remaining,operation='replace');d.handled.add('ward.absorb')
 elif event=='tick':
  q=d.status('qiankun')
  if q and now>=q['next_tick']and now<=q['end_at']+.25:
   if 'wanxiang_core_tick'not in c.get('existing_effects',()):d.change(9,1 if q.get('fusion')and q['healing']else 2)
   d.own['statuses']['qiankun']['next_tick']+=max(1,math.floor(now-q['next_tick'])+1);d.handled.add('core.resource')
  l=d.status('liuyun_first')
  if l and now>=l['next_tick']and now<=l['end_at']:
   d.own['statuses']['liuyun_first']['next_tick']=now+.25
   _action(d,LIUYUN,'periodic_area_damage',coefficient_from_root=11160602,interval_seconds=.25,
    additional_hits=1,trigger_recursive=False,require_trusted_registry=True,replace_existing_periodic_schedule=True)
   d.handled.add('liuyun.tick')
  for tag,h in list(d.own['statuses'].items()):
   if not tag.startswith('ranqing:'):continue
   p=next((p for p in(_party(d)+_valid_friends(d,c.get('trusted_friends',()))if c.get('friendly_authorized')is True else _party(d))if p['actor']==h['target']and p['generation']==h['target_generation']),None)
   if p and(now>=h['next_tick']or(h['enhanced']and p['hp'][0]*2<p['hp'][1]))and now<=h['end_at']+.25:
    ticks=h['ticks_left']if h['enhanced']and p['hp'][0]*2<p['hp'][1]else 1
    _heal(d,RANQING,p,ticks,h['multiplier']);h['ticks_left']-=ticks;h['next_tick']+=max(1,math.floor(now-h['next_tick'])+1)
    if h['ticks_left']<=0:d.remove_status(tag)
    else:d.own['statuses'][tag]=h
    d.handled.add('ranqing.enhanced'if ticks>1 else'ranqing.hot')
  for tag,root in(('biluo',BILUO),('ward_channel',WARD)):
   ch=d.status(tag)
   if ch and now>=ch['next_tick']and now<=ch['end_at']+.25:
    d.own['statuses'][tag]['next_tick']+=max(1,math.floor(now-ch['next_tick'])+1)
    if root==BILUO:
     for p in _party(d):_heal(d,ch['source']if ch.get('fusion')else BILUO,p,2,ch['multiplier']*(1.5 if ch['enhanced']and p['hp'][0]*2<p['hp'][1]else 1))
     d.handled.update(('biluo.channel','biluo.fuxin'))
    elif ch['stage']<4:
     _ward_stage(d,ch['multiplier'],ch['stage']+1,ch['receipt']);d.own['statuses'][tag]['stage']+=1
  x=d.status('xumo')
  if x and now>=x['next_tick']and now<=x['end_at']+.25:
   missing=d.pair(9)[1]-d.pair(9)[0];gain=min(20,d.pair(1)[0]//5,missing,100-x['total'])
   if gain>=5:
    d.spend(1,gain*5);d.change(9,gain);d.own['statuses']['xumo'].update(next_tick=x['next_tick']+max(1,math.floor(now-x['next_tick'])+1),total=x['total']+gain)
    d.handled.add('xumo.convert')
   else:d.remove_status('xumo')
 return d.finish()

def _group_heal(d,root,percent):
 return sum(_heal(d,root,p,percent)for p in _party(d))
def feature_matrix():
 return [dict(feature=f,root=r,description=t,owner=o,status='pure_candidate_owner_adapter_pending'if o=='new'else'delegated_existing_owner_not_reverified',runtime_verified=False)for f,r,t,o in FEATURES]
