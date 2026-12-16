"""Shaolin description rules in the shared career-mechanics dispatcher.

Only career_semantics['6'] changes. Literal descriptions beat LOCAL values.
The owner must stage preflight/cost/hit in one detached transaction, persist
once, then install and execute actions. Never learn hidden follow-up children.
Native110100 is the original angry stance gate;150011 belongs to another
career. Basic hit rewards settle once per actual phase in this ledger;
XP costs and Shenbing retain their existing owners.
"""
import math
from native_career_mechanic_state import Draft,profile_fingerprint
import native_shaolin_fusion as fusion

CAREER=6
BASIC=11001001;BODHI=11003101;DASH=11007001;LUOHAN=11009001
KING=11006001;MIRROR=11005000;HEAR=11010000;ARRAY=11001800
ASH=11008005;STANCE=11015001;FERRY=11012000;WUSHENG=11013002
XP=11013500;PASSIVE=11013600
ROOTS=(BASIC,BODHI,DASH,LUOHAN,KING,MIRROR,HEAR,ARRAY,ASH,STANCE,FERRY,WUSHENG,XP,PASSIVE,*sorted(fusion.ROOTS))
YA_ONLY=frozenset((BASIC,BODHI));NU_ONLY=frozenset((DASH,KING,ASH,FERRY))
AIR=frozenset((DASH,LUOHAN,MIRROR,ASH,FERRY))
GROUP_FAMILIES=((11003012,11003013,11003011),(11001010,11001009,11001008),
 (11008012,11008011,11008013),(11009022,11009021,11009023),
 (11002012,11002011,11002013),(11013013,11013012,11013011))
POLICY='human-approved-shaolin-description-pure-v1'
POLICY_VALUES=dict(stance_entry_zen=10,angry_drain_per_second=2,battle_gain_per_second=1,
 out_of_battle_loss_per_second=10,tick_seconds=1,no_backlog=True,
 bodhi_followup_seconds=5,luohan_followup_seconds=3,
 bodhi_followup_receipt_seconds=8,luohan_followup_receipt_seconds=8,
 followup_receipt_policy='LOCAL accepted phase identity lease; does not extend the 5s/3s cast-admission window',
 bodhi_basic_enhance_seconds=5,bodhi_basic_damage_multiplier=1.2,
 bodhi_basic_attack_speed_multiplier=1.2,elite_heal_percent=30,
 mirror_seconds=1.6,mirror_retreat_cm=724.516881942749,king_armor_seconds=.6,
 array_seconds=6,array_tick_seconds=1,array_radius_cm=500,
 wusheng_seconds=10,wusheng_attack_multiplier=1.2,wusheng_speed_multiplier=1.2,
 wusheng_luohan_multiplier=1.5,more_targets_add=.1,more_targets_cap=.5,
 luohan_qisha_super_armor_multiplier=4,
 control_seconds=2,knockback_cm=300,hear_knockback_radius_cm=400,
 hear_knockback_policy='LOCAL 400cm selection; grounded 300cm outward motion for private/shared NPCs through the owning Store; native impulse animation unverified',assist_damage_multiplier=1.,
 passive_max_hit_add=.1,passive_max_crit_add=.1,xp_seconds=6,
 missing_original_child='11003301/11003401 absent captured runtime rows; Bodhi uses explicit LOCAL source-root fallback. Luohan second uses retained declared11009201.',
 no_evidence='This version has no Foyin-stack/shield/frontal-block contract; not invented')

FEATURES=(
 ('basic.chain',BASIC,'原三段连招系数/顺序','native_basic_attacks'),
 ('basic.zen',BASIC,'第三段真实命中+10禅，每实际阶段一次','new'),
 ('basic.cd',BASIC,'真实NPC命中一二段-2秒/三段-3秒菩提，每实际阶段一次','new'),
 ('basic.area',BASIC,'前方区域范围伤害','new'),
 ('stance.gates',STANCE,'雅怒原门槛，明确姿态而非错误toggle','new'),
 ('stance.toggle',STANCE,'主动切换/入怒扣禅','new'),
 ('stance.battle',STANCE,'战斗随时间增长/脱战快速消退','new'),
 ('stance.drain',STANCE,'怒每秒消耗，零禅自动回雅','new'),
 ('bodhi.first',BODHI,'第一段施放+10禅','new'),
 ('bodhi.followup',BODHI,'5秒第二次施放窗口/一次消费/不重收费或重置CD','new'),
 ('bodhi.execute',BODHI,'二段20%以下双倍/必会心','new'),
 ('bodhi.elite',BODHI,'二段终结精英回血刷新CD','new'),
 ('bodhi.enhance',BODHI,'一段强化三昧伤害和攻速','new'),
 ('dash.damage',DASH,'原伤害系数','native_gameplay'),
 ('dash.area',DASH,'选定目标圆形区域伤害','new'),
 ('dash.air',DASH,'明确低空可用','new'),
 ('dash.longzhu',DASH,'实际珑铸资格施距+3米','new'),
 ('luohan.first',LUOHAN,'一段击退','new'),
 ('luohan.second',LUOHAN,'二段蓄力前方击倒/大量定力','new'),
 ('luohan.area',LUOHAN,'二段前方所有敌人使用替换选区','new'),
 ('luohan.stance',LUOHAN,'雅施放后明确切怒','new'),
 ('luohan.air',LUOHAN,'明确低空可用','new'),
 ('king.damage',KING,'原伤害/定力数值','native_gameplay'),
 ('king.armor',KING,'跃起短暂霸体蓄力','new'),
 ('king.area',KING,'范围攻击','new'),
 ('king.cd',KING,'真实非玩家命中寂灭CD-11秒/每次施法只一次','new'),
 ('mirror.cleanse',MIRROR,'解控和破定且压制中可用','new'),
 ('mirror.retreat',MIRROR,'固定距离后撤/过程中免普通伤控','new'),
 ('mirror.stance',MIRROR,'怒施放后明确切雅','new'),
 ('mirror.air',MIRROR,'明确低空可用','new'),
 ('hear.cleanse',HEAR,'解控破定/压制可用','new'),
 ('hear.knockback',HEAR,'震开周围目标','new'),
 ('hear.zen',HEAR,'恢复10禅意','new'),
 ('hear.stance',HEAR,'雅施放后明确切怒','new'),
 ('array.protection',ARRAY,'阵内自身保持霸体/免普通伤控','new'),
 ('array.periodic',ARRAY,'法阵持续伤害/有限tick','new'),
 ('ash.chain',ASH,'原连续砸击阶段/系数','native_entry_skills'),
 ('ash.rush',ASH,'扑向可信目标','new'),
 ('ash.air',ASH,'明确低空可用','new'),
 ('ash.longzhu',ASH,'实际珑铸资格施距+2米','new'),
 ('ferry.chain',FERRY,'五式原阶段/系数','native_entry_skills'),
 ('ferry.air',FERRY,'明确低空可用','new'),
 ('wusheng.stats',WUSHENG,'外功/移动速度提升','new'),
 ('wusheng.once',WUSHENG,'伏魔一次强化','new'),
 ('wusheng.zen',WUSHENG,'每秒恢复原4禅意','new'),
 ('wusheng.stance',WUSHENG,'雅施放后明确切怒','new'),
 ('xp.damage',XP,'原500杀意费用/五段原范围伤害','native_entry_skills'),
 ('xp.stance',XP,'切怒/杀意持续期间免怒耗禅','new'),
 ('passive.scaling',PASSIVE,'雅低禅高命中/怒高禅高会心','new'),
 ('passive.defense',PASSIVE,'怒外防和韧劲各5%','new'),
 ('knack.59102',BODHI,'武曲：菩提击飞','new'),
 ('knack.59103',BODHI,'七杀：仅一段，非玩家伤害翻倍','new'),
 ('knack.59104',BODHI,'破军：一段范围伤害','new'),
 ('knack.59302',ARRAY,'武曲：单体命中击退','new'),
 ('knack.59303',ARRAY,'七杀：打击半径加倍，非玩家拉至身前、伤害+50%','new'),
 ('knack.59304',ARRAY,'破军：法阵3秒，30米内攻击自身的敌人每0.5秒最多反弹一次','new'),
 ('knack.59502',ASH,'武曲：施距+2米','new'),
 ('knack.59503',ASH,'七杀：非玩家增伤30%','new'),
 ('knack.59504',ASH,'破军：击杀刷新金刚CD','new'),
 ('knack.59702',LUOHAN,'武曲：二段只命中一人+20%','new'),
 ('knack.59703',LUOHAN,'七杀：仅一段，周围非玩家范围伤害，非玩家霸体四倍','new'),
 ('knack.59704',LUOHAN,'破军：二段越多越高','new'),
 ('knack.59902',DASH,'武曲：命中单个玩家时伤害提高30%','new'),
 ('knack.59903',DASH,'七杀：命中非玩家减少寂灭尘劫11秒调息','new'),
 ('knack.59904',DASH,'破军：选中区域伤害并击飞，命中玩家越多伤害越高','new'),
 ('knack.60002',WUSHENG,'武曲：调息减少5秒，已投影字段64不重复扣减','new'),
 ('knack.60003',WUSHENG,'七杀：全队期间非玩家伤害+30%','new'),
 ('knack.60004',WUSHENG,'破军：全队期间外功+10%','new'),
 ('shenbing.delegate',BODHI,'神兵/饮血原有奖励使用其独立收据','native_shenbing'))

def _hit(c):
 return (c.get('hit')is True and type(c.get('damage'))is int and c['damage']>0
  and type(c.get('target'))is int and c['target']>0 and type(c.get('killed'))is bool)

def _count(c):
 n=c.get('target_count');return n if type(n)is int and n>=0 else None

def _inside_array(status,c):
 origin=tuple(status.get('origin',()));position=tuple(c['position'])
 return len(origin)==4 and origin[3]==position[3]and math.dist(origin[:3],position[:3])<=POLICY_VALUES['array_radius_cm']

def _receipt(c):return f"{c.get('root')}:{c.get('flow',0)}:{c.get('generation',0)}"

def _action(d,source,kind,**values):
 d.action(kind,**values);d.actions[-1].update(source_root=source,trigger_root=d.root)

def _stance(d,value,feature):
 d.own['counters']['stance']=value
 d.own['counters'].setdefault('next_zen_tick',d.now+1)
 _action(d,STANCE,'stance',stance=value,native_buff=110100,operation='set'if value=='nu'else'remove',
  replace_legacy_toggle=True,do_not_touch_buff=150011)
 d.handled.add(feature)

def _control(d,mode,feature,**kw):
 d.action('control',target=d.context.get('target'),control=mode,seconds=2,radius_cm=500,
  distance_cm=300,require_trusted_hostile=True,require_not_control_immune=True,
  native_animation_verified=False,**kw);d.handled.add(feature)

def _area(d,feature,**kw):
 d.action('attack_shape',replace_target_set=True,require_trusted_registry=True,
  fallback_radius_cm=500,source='original-selection-or-explicit-LOCAL-radius',**kw)
 d.handled.add(feature)

def _cd(d,root,delta=None):
 if root in d.profile.get('skills',()):d.cooldown(root,delta_ms=delta,reset=delta is None)

def _recast(d,tag,seconds,first_phase,second_phase):
 c=d.context;s=d.status(tag)
 if s:
  if s['flow']==c.get('flow') and s['generation']==c.get('generation'):
   raise ValueError('Followup requires a new authenticated request')
  d.remove_status(tag);phase=2
  receipt_seconds=POLICY_VALUES['bodhi_followup_receipt_seconds'if tag=='bodhi_window'else'luohan_followup_receipt_seconds']
  d.set_status(tag+'_second',receipt_seconds,cast_receipt=_receipt(c))
  d.action('entry_branch',phase=second_phase,stage=2,operation='consume_followup',
   original_flow=s['flow'],original_generation=s['generation'],reuse_root_cd=True,
   charge_again=False,hidden_child_authorized_by_root_only=True,
   original_child_row_available=False,local_fallback_root=d.root)
  if d.root==LUOHAN:
   d.actions[-1].update(original_leaf=11009201,original_child_row_available=True)
 else:
  if c.get('requested_stage')==2:raise ValueError('Followup window closed')
  d.set_status(tag,seconds,flow=c.get('flow'),generation=c.get('generation'))
  d.action('entry_branch',phase=first_phase,stage=1,operation='open_followup',
   window_seconds=seconds,reuse_root_cd=False,charge_again=True)
  phase=1
 return phase

def _second(d,tag):
 s=d.status(tag+'_second')
 return bool(s and s.get('cast_receipt')==_receipt(d.context))

def _more(d,key='target_count'):
 n=d.context.get(key)
 if type(n)is not int:return None
 if n is not None and n>1:d.modify('damage_multiplier',1+min(.5,(n-1)*.1),operation='multiply')
 return n

def _projected(d,gid,field):
 for row in d.profile.get('resources',{}).get('rows',()):
  if row['id']!=d.root:continue
  if any(x.get('row_id')==gid and x.get('field')==field for x in row.get('_knack_semantics',{}).get('applied',())):return True
 return False

def evaluate(event,profile,state,context):
 if profile.get('id')!=CAREER:return None
 if event not in('cast','hit','incoming','tick','before_damage','reset'):raise ValueError('Unknown Shaolin event')
 c=dict(context)
 if event=='tick'and not c.get('event_id'):c['event_id']='tick:'+str(math.floor(c['now']*1000))
 d=Draft(event,profile,state,c)
 if d.own.get('scope')!=list(d.scope):
  d.own.clear();d.own.update(statuses={},once=[],counters={},scope=list(d.scope));d.duplicate=False
 if d.duplicate:return d.finish()
 for family in GROUP_FAMILIES:
  if sum(d.selected(g)for g in family)>1:raise ValueError('Mutually exclusive Shaolin forms')
 if event=='reset'or (event=='tick'and d.pair(0)[0]==0):
  d.own['statuses'].clear();d.own['counters'].clear()
  _action(d,STANCE,'revoke_owned_effects',namespace='shaolin',native_stance_buff=110100)
  return d.finish()
 counts=d.own['counters'];stance=counts.get('stance')
 if stance is None:
  # Owner supplies exact original110100 snapshot; unknown is not assumed Nu.
  native=c.get('native_angry_stance')
  if type(native)is bool:stance='nu'if native else'ya'
  else:
   buff=state.get('buffs',{}).get(str(d.actor),{}).get('110100')
   stance='nu'if buff and buff['until']>d.now else'ya'
  counts['stance']=stance
 root=d.root;now=d.now
 if event!='cast':fusion.evaluate(d,stance)
 if event=='cast':
  if c.get('accepted')is not True:return d.finish()
  if d.pair(0)[0]==0:raise ValueError('Dead actor cannot cast')
  if root not in ROOTS or root==PASSIVE:raise ValueError('Unlearned/passive Shaolin cast')
  if root not in profile.get('skills',()):raise ValueError('Shaolin root not learned')
  if root in YA_ONLY and stance!='ya':raise ValueError('Requires Ya stance')
  if root in NU_ONLY and stance!='nu':raise ValueError('Requires Nu stance')
  fusion.evaluate(d,stance)
  d.handled.add('stance.gates')
  if root in AIR and c.get('source_airborne')is True:
   d.modify('allow_low_airborne',1,operation='replace')
   d.handled.add({DASH:'dash',LUOHAN:'luohan',MIRROR:'mirror',ASH:'ash',FERRY:'ferry'}[root]+'.air')
  if root==STANCE:
   if stance=='ya':d.spend(9,10);_stance(d,'nu','stance.toggle')
   else:_stance(d,'ya','stance.toggle')
  if root in(LUOHAN,HEAR,WUSHENG,XP):
   _stance(d,'nu',{LUOHAN:'luohan',HEAR:'hear',WUSHENG:'wusheng',XP:'xp'}[root]+'.stance')
  if root==BODHI:
   phase=1
   if not d.selected(11003013):
    phase=_recast(d,'bodhi_window',5,11003101,11003301);d.handled.add('bodhi.followup')
   elif c.get('requested_stage')==2:raise ValueError('一念菩提七杀仅有一段')
   if phase==1:
    d.change(9,10);d.handled.add('bodhi.first')
    d.set_status('bodhi_enhance',5);d.handled.add('bodhi.enhance')
  if root==LUOHAN:
   phase=1
   if not d.selected(11009021):phase=_recast(d,'luohan_window',3,11009101,11009201)
   elif c.get('requested_stage')==2:raise ValueError('罗汉伏魔七杀仅有一段')
   d.handled.add('luohan.first'if phase==1 else'luohan.second')
   if phase==2:
    empower=d.status('luohan_empower');d.remove_status('luohan_empower')
    if empower and(not empower.get('team_source')or empower['team_source']in c.get('shaolin_team_empower_sources',())):
     d.set_status('luohan_empowered_cast',POLICY_VALUES['luohan_followup_receipt_seconds'],
      cast_receipt=_receipt(c),team_source=empower.get('team_source'))
     d.handled.add('wusheng.once')
  if root in(MIRROR,HEAR):
   d.action('cleanse',target=d.actor,control=True,broken_determination=True,
    usable_while_suppressed=True,only_owned_negative_states=True)
   d.modify('allow_while_suppressed',1,operation='replace')
   d.handled.add('mirror.cleanse'if root==MIRROR else'hear.cleanse')
   if root==MIRROR:
    _stance(d,'ya','mirror.stance');d.set_status('mirror_immunity',1.6)
    d.action('movement',mode='retreat',distance_cm=POLICY_VALUES['mirror_retreat_cm'],direction='negative_owner_facing',
     require_terrain_validation=True,native_motion_if_available=True)
    d.handled.add('mirror.retreat')
   else:
    d.change(9,10);d.handled.add('hear.zen')
  if root==KING:d.set_status('king_armor',.6);d.handled.add('king.armor')
  if root==ARRAY:
   d.set_status('array',3 if d.selected(11001008)else 6,next_tick=now+1,origin=c.get('position'),form=next((g for g in GROUP_FAMILIES[1]if d.selected(g)),0))
   d.handled.update(('array.protection','array.periodic'))
  if(root==ASH and c.get('actual_manual_input',{}).get('index',0)==0
     and c.get('target_alive')is True and c.get('target_is_enemy')is True and type(c.get('target'))is int):
   d.action('movement',mode='rush_to_target',target=c['target'],stop_distance_cm=150,
    require_terrain_validation=True,require_trusted_registry=True);d.handled.add('ash.rush')
  if root==WUSHENG:
   d.set_status('wusheng',10,next_tick=now+1,qisha=d.selected(11013012),pojun=d.selected(11013011),
    flow=c['flow'],generation=c['generation'],profile=profile_fingerprint(profile))
   d.set_status('luohan_empower',10);d.handled.update(('wusheng.stats','wusheng.zen','wusheng.once'))
   d.action('stat_lease',tag='shaolin_wusheng',duration=10,
    external_attack_multiplier=1.2,speed_multiplier=1.2,do_not_stack_same_caster=True)
   if d.selected(11013013):
    if not _projected(d,11013013,64):_cd(d,WUSHENG,-5000)
    d.handled.add('knack.60002')
   if d.selected(11013012)or d.selected(11013011):
    q=d.selected(11013012)
    d.action('team_aura',duration=10,radius_cm=3000,require_authenticated_party=True,
     include_self=True,nonplayer_damage_multiplier=1.3 if q else 1,
     external_attack_multiplier=1 if q else 1.1,tag='shaolin_wusheng',
     do_not_stack_same_caster=True)
    d.handled.add('knack.60003'if q else'knack.60004')
  if root==XP:
   d.set_status('xp_no_drain',6,receipt=c.get('xp_sequence_receipt'))
   d.action('delegate',owner='native_entry_skills',operation='actual_xp_sequence_cost_and_damage',no_extra_xp_charge=True)
  if root==DASH:d.handled.add('dash.longzhu')
  if root==ASH:
   d.handled.add('ash.longzhu')
   if d.selected(11008012):
    d.handled.add('knack.59502')
 elif event=='before_damage':
  if root==MIRROR and d.once('mirror_motion:'+_receipt(c)):
   d.set_status('mirror_immunity',1.6);d.handled.add('mirror.retreat')
  if root in(BASIC,DASH,KING)or(root==BODHI and not _second(d,'bodhi_window')and d.selected(11003011)):
   f={BASIC:'basic.area',DASH:'dash.area',KING:'king.area',BODHI:'knack.59104'}[root]
   _area(d,f,shape='target_circle'if root==DASH else'original_front_or_circle')
  if root==LUOHAN and _second(d,'luohan_window'):
   _area(d,'luohan.area',shape='original_front',damage_baseline='retained-undecorated-original-row',
    no_extra_damage=True)
  if root==DASH and d.selected(11002013):
   _more(d,'target_player_count');d.handled.add('knack.59904')
  if root==DASH and d.selected(11002012)and c.get('target_is_player')is True and _count(c)==1:
   d.modify('damage_multiplier',1.3,operation='multiply');d.handled.add('knack.59902')
  if root==BASIC and d.status('bodhi_enhance'):
   d.modify('damage_multiplier',1.2,operation='multiply');d.modify('attack_speed_multiplier',1.2,operation='multiply');d.handled.add('bodhi.enhance')
  if root==BODHI and _second(d,'bodhi_window'):
   hp=c.get('target_hp_before')
   if type(hp)in(tuple,list)and len(hp)==2 and all(type(x)is int for x in hp)and hp[1]>0 and 0<hp[0]*5<=hp[1]:
    if 'shaolin_blood_execute'not in c.get('existing_effects',()):
     d.modify('damage_multiplier',2,operation='multiply');d.modify('force_crit',1,operation='replace')
    d.handled.add('bodhi.execute')
  if root==LUOHAN:
   if d.selected(11009021)and c.get('target_is_player')is False and c.get('target_super_armor')is True:
    d.modify('damage_multiplier',POLICY_VALUES['luohan_qisha_super_armor_multiplier'],operation='multiply');d.handled.add('knack.59703')
   if _second(d,'luohan_window'):
    if d.selected(11009022)and _count(c)==1:d.modify('damage_multiplier',1.2,operation='multiply');d.handled.add('knack.59702')
    if d.selected(11009023)and _more(d)is not None:d.handled.add('knack.59704')
    s=d.status('luohan_empowered_cast')
    if(s and s['cast_receipt']==_receipt(c)
       and(not s.get('team_source')or s['team_source']in c.get('shaolin_team_empower_sources',()))):
     d.modify('damage_multiplier',1.5,operation='multiply');d.handled.add('wusheng.once')
  if c.get('target_is_player')is False:
   for r,g,v,f in((BODHI,11003013,2.,'knack.59103'),(ARRAY,11001009,1.5,'knack.59303'),(ASH,11008011,1.3,'knack.59503')):
    if root==r and d.selected(g):d.modify('damage_multiplier',v,operation='multiply');d.handled.add(f)
  # Party recipient leases must come from trusted aura owner, never client flags.
  w=d.status('wusheng')
  if w:
   # 基础外攻/速度由施放事务的stat_lease消费，伤害报价不能再次相乘。
   d.handled.add('wusheng.stats')
   if w['qisha']and c.get('target_is_player')is False:
    if 'shaolin_wusheng_qisha'not in c.get('existing_effects',()):d.modify('damage_multiplier',1.3,operation='multiply')
    d.handled.add('knack.60003')
   if w['pojun']:
    if 'shaolin_wusheng_pojun'not in c.get('existing_effects',()):d.modify('external_attack_multiplier',1.1,operation='multiply')
    d.handled.add('knack.60004')
  cur,mx=d.pair(9)
  if mx and 'shaolin_passive_scaling'not in c.get('existing_effects',()):
   d.modify('hit_add'if stance=='ya'else'crit_add',.1*((1-cur/mx)if stance=='ya'else cur/mx));d.handled.add('passive.scaling')
 elif event=='hit'and root==HEAR and c.get('phase')==HEAR and c.get('damage_source')=='owner':
  d.action('control_area',control='knockback',radius_cm=POLICY_VALUES['hear_knockback_radius_cm'],
   distance_cm=POLICY_VALUES['knockback_cm'],seconds=POLICY_VALUES['control_seconds'],
   direction='away_from_caster',require_trusted_registry=True,native_animation_verified=False)
  d.handled.add('hear.knockback')
 elif event=='hit'and(_hit(c)or root in(BASIC,DASH)and c.get('actual_attack_landed')is True):
  if root==BASIC:
   sid=c['phase'];receipt=_receipt(c)+':'+str(sid)+':'+str(c['ordinal'])
   landed=c.get('actual_attack_landed')is True or _hit(c)
   if sid==11001301 and landed and d.once('basic_zen:'+receipt):
    d.change(9,10);d.handled.add('basic.zen')
   if(landed and c.get('target_is_player')is False and sid in(11001101,11001201,11001301)
      and d.once('basic_cd:'+receipt)):
    _cd(d,BODHI,-3000 if sid==11001301 else-2000);d.handled.add('basic.cd')
  if root==BODHI:
   second=_second(d,'bodhi_window')
   if d.selected(11003012):_control(d,'launch','knack.59102')
   if second and c['killed']and c.get('target_is_elite')is True and d.once('bodhi_elite:'+_receipt(c)):
    if 'shaolin_blood_elite'not in c.get('existing_effects',()):d.heal(30);_cd(d,BODHI)
    d.handled.add('bodhi.elite')
  if root==LUOHAN:
   second=_second(d,'luohan_window')
   geometry=c.get('primary_area_geometry',{})
   if not d.selected(11009021)or geometry.get('selected_target',c['target'])==c['target']:
    _control(d,'knockdown'if second else'knockback','luohan.second'if second else'luohan.first')
   if second:d.action('determination_damage',target=c['target'],from_original_phase=True,original_phase=11009201,extra_application=False)
  if root==KING and c.get('target_is_player')is False and d.once('king_cd:'+_receipt(c)):
   _cd(d,ASH,-11000);d.handled.add('king.cd')
  if root==ARRAY and d.selected(11001010)and _count(c)==1:_control(d,'knockback','knack.59302')
  if root==ASH and d.selected(11008013)and c['killed']and d.once('ash_reset:'+_receipt(c)):_cd(d,DASH);d.handled.add('knack.59504')
  if root==DASH and d.selected(11002011)and c.get('target_is_player')is False and d.once('dash_ash_cd:'+_receipt(c)):
   _cd(d,ASH,-11000);d.handled.add('knack.59903')
  if root==DASH and d.selected(11002013):_control(d,'launch','knack.59904')
 elif event=='incoming':
  array=d.status('array')
  if (array and array['form']==11001008 and c.get('attacker_is_player')is False
      and c.get('incoming_is_attack')is True and c.get('attacker_is_enemy')is True
      and c['distance_cm']<=3000 and _inside_array(array,c) and now>=array.get('reflect_ready',0)):
   d.own['statuses']['array']['reflect_ready']=now+.5
   _action(d,ARRAY,'counter_attack',target=c['attacker'],maximum_range_cm=3000,shaolin_array_reflect=True,
    coefficient_from_root=ARRAY,coefficient_policy='LOCAL 破军反弹沿用法阵单跳系数',trigger_recursive=False)
   d.handled.add('knack.59304')
  if d.status('mirror_immunity')or array and _inside_array(array,c):
   if c.get('incoming_ordinary')is True:d.modify('incoming_damage_multiplier',0,operation='replace')
   if c.get('incoming_control_ordinary')is True:d.modify('immune_control',1,operation='replace')
   d.handled.add('mirror.retreat'if d.status('mirror_immunity')else'array.protection')
  if d.status('king_armor')and c.get('incoming_control_ordinary')is True:
   d.modify('immune_control',1,operation='replace');d.handled.add('king.armor')
  if stance=='nu'and 'shaolin_passive_defense'not in c.get('existing_effects',()):
   d.modify('external_defense_multiplier',1.05,operation='multiply');d.modify('tenacity_multiplier',1.05,operation='multiply');d.handled.add('passive.defense')
 elif event=='tick':
  if c.get('xp_sequence_active')is False:d.remove_status('xp_no_drain')
  last=counts.get('next_zen_tick')
  if last is None:counts['next_zen_tick']=now+1
  elif now>=last:
   counts['next_zen_tick']=now+1
   if c.get('battle')is True:d.change(9,1);d.handled.add('stance.battle')
   elif c.get('battle')is False:d.change(9,-10);d.handled.add('stance.battle')
   if stance=='nu'and c.get('xp_sequence_active')is not True and not d.status('xp_no_drain'):
    d.change(9,-2);d.handled.add('stance.drain')
  w=d.status('wusheng')
  if w and now>=w['next_tick']:
   d.change(9,4);d.own['statuses']['wusheng']['next_tick']=now+1;d.handled.add('wusheng.zen')
  if stance=='nu'and d.pair(9)[0]==0:_stance(d,'ya','stance.drain')
  a=d.status('array')
  if a and a['form']!=11001008 and now>=a['next_tick']:
   d.own['statuses']['array']['next_tick']=now+1
   _action(d,ARRAY,'periodic_area_damage',origin=a.get('origin'),radius_cm=1000 if a['form']==11001009 else 500,
    coefficient_from_root=ARRAY,interval_seconds=1,require_trusted_registry=True,
    event_id=d.key,form_snapshot=a['form'],trigger_recursive=False,
    require_scene_position_revalidation=True)
   d.handled.add('array.periodic')
 return d.finish()

def feature_matrix():
 return [dict(feature=f,root=r,description=t,owner=o,
  status='pure_candidate_owner_adapter_pending'if o=='new'else'delegated_existing_owner_not_reverified',
  runtime_verified=False)for f,r,t,o in FEATURES]
