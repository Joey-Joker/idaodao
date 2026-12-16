"""Pure Conglong description proposals; retained literals plus labelled LOCAL gaps.

Only career_semantics['10']; no files, native calls, timers, original-owner
mutation or learned-child authorization. Actual event/target/weapon facts must
come from the existing owner. One Store success precedes installing effects.
"""
import math
from native_career_mechanic_state import Draft
from native_career_mechanic_state import profile_fingerprint
CAREER=10
KIRIN=11112000;HAN=11114000;BASIC=11115001;XP=11117001;XUAN=11118001
XUAN_QISHA=11118501
LONGWEI='longwei'
BAXIA=11119001;PULAO=11121001;TIGER=11123101;TAOTIE=11124001;WOLF=11126001
GUIHE=11127001;FEIHONG=11128001;PASSIVE=11129001;GUARD=11131001
HUALONG_Q=11132001;HUALONG_P=11132005
ROOTS=(KIRIN,HAN,BASIC,XP,XUAN,BAXIA,PULAO,TIGER,TAOTIE,WOLF,GUIHE,FEIHONG,PASSIVE,GUARD,HUALONG_Q,HUALONG_P)
OPTIONAL_ROOTS=(HUALONG_Q,HUALONG_P)
PHASES={KIRIN:(11112100,11112200,11112300,11112400,11112600),
 BASIC:(11115101,11115201,11115301),XUAN:(11118101,11118201,11118301,11118411),
 HUALONG_Q:(11132002,11132003,11132004),HUALONG_P:(11132006,11132007,11132008)}
FAMILIES=((11111009,11111008,11111006),(11111012,11111011,11111010),
 (11111033,11111032,11111034),(11111041,11111040,11111042),
 (11111024,11111023,11111025),(11111045,11111044,11111043))
AIR=frozenset((KIRIN,HAN,XUAN,TIGER,GUIHE))
TARGETED=frozenset((KIRIN,XUAN,WOLF))
POLICY='human-approved-conglong-description-pure-v1'
POLICY_VALUES=dict(passive_longmang_per_second=1,feihong_longmang_per_second=10,
 feihong_speed_multiplier=1.2,feihong_wuchen_seconds=8,han_wuchen_seconds=1.5,
 han_original_retreat_cm=624.8132319450378,guihe_original_retreat_cm=700,
 retreat_immunity_seconds=.8011490106582642,tiger_original_rush_cm=1518.3041097521782,
 instant_resource_cost=30,instant_damage_multiplier=1.5,instant_request='auto if affordable unless explicit request_instant=False;true insufficient rejects',
 pulao_qisha_resource_cost=100,pulao_qisha_nonplayer_damage_multiplier=4.,
 pulao_qisha_policy='11111023长提示：已选七杀根消耗100龙芒重击，仅非玩家伤害+300%；不叠30龙芒瞬击',
 pulao_qisha_unresolved_original=['裂蒲牢原控制回调；保留原11121501动作，不猜控制参数'],
 basic_phase_gains=[3,3,4],xuan_phase_gains=[2,2,3,3],
 elite_heal_percent=30,elite_xp=50,followup_seconds=3,
 more_target_add=.1,more_target_cap=.5,wolf_cd_per_extra_target_ms=1000,tiger_cd_per_target_ms=1000,
 guard_seconds=3,guard_counter_seconds=3,control_seconds=2,control_radius_cm=500,
 guard_counter_damage_source=TIGER,guard_counter_damage_multiplier=1.,
 short_stab_damage_multiplier=1.,short_qisha_nonplayer_multiplier=2.,
 longwei_seconds=20,longwei_cap=20,longwei_giant_damage_multiplier=5.,longwei_giant_consumes=20,
 longwei_giant_after_consume_replants=1,area_fallback_radius_cm=500,
 taotie_pojun_armor_seconds=2,short_stab_has_native_child=False,
 feihong_mowu_policy='七杀按原门派长提示将无尘替换为自身及全队20秒非玩家伤害+20%；破军保留8秒队友无尘。LOCAL队伍同层3000cm；不猜原Buff。',
 missing_child_policy='source-root LOCAL fallback; never synthesize native child row/learn hiddenC2S',
 current_longzhu_requires_no_extra_earned_flag=True,front_missing_width_cm=400,front_missing_height_cm=300,
 xuan_fourth_numeric_policy='LOCAL11118411动作/同捕获11118401数值，不宣称原回调',
 wolf_anchor_reach_cm=700,wolf_damage_envelope_cm=1200,
 wolf_qisha_nonplayer_multiplier=2., # 长提示“大幅增加”未给原倍率，沿同门高额伤害的本地数值。
 instant_timing_policy='原前摇归零；原后摇/CD保留，增伤绑定已付费阶段避免慢轮询丢失',
 long_blade_policy='LOCAL按已学根/真实短刺分支区分，公共范围每实际命中各自叠层',
 no_backlog=True)
FEATURES=(
 ('kirin.chain',KIRIN,'五式原编号与伤害','native_entry_skills'),
 ('kirin.resource',KIRIN,'每个实际施放段+3/全五段15，不按根预付','new'),
 ('kirin.target',KIRIN,'真实选中活目标才可施放','new'),
 ('kirin.air',KIRIN,'明确低空可用','new'),
 ('han.cleanse',HAN,'解控破定/压制中可用/固定后撤','new'),
 ('han.wuchen',HAN,'原1.5秒无尘','new'),
 ('han.air',HAN,'明确低空可用','new'),
 ('basic.chain',BASIC,'原三段连招编号系数','native_basic_attacks'),
 ('basic.area',BASIC,'前方区域群伤','new'),
 ('basic.resource',BASIC,'各真实命中段回复龙芒总10','new'),
 ('basic.wolf_reset',BASIC,'第三段真命中刷新封狼','new'),
 ('xp.damage',XP,'原杀意费用与多段范围伤害','native_entry_skills'),
 ('xuan.chain',XUAN,'原四段编号伤害','native_entry_skills'),
 ('xuan.target',XUAN,'真实选中活目标门槛','new'),
 ('xuan.air',XUAN,'明确低空可用','new'),
 ('xuan.resource',XUAN,'每个实际施放段回复龙芒/总10','new'),
 ('xuan.execute',XUAN,'20%以下双倍/必会心','new'),
 ('xuan.elite',XUAN,'精英终结回血/少量杀意/原50龙芒/刷新CD','new'),
 ('xuan.longzhu',XUAN,'当前菜单珑铸末段命中飞鸿CD-2秒','new'),
 ('baxia.area',BAXIA,'前方伤害定力/选区','new'),
 ('baxia.instant',BAXIA,'真实龙芒消费换瞬击增伤','new'),
 ('baxia.longzhu',BAXIA,'当前菜单珑铸范围+1米','new'),
 ('pulao.area',PULAO,'前方伤害定力','new'),
 ('pulao.instant',PULAO,'原被动文字允许龙芒强化瞬击','new'),
 ('tiger.rush',TIGER,'沿角色面向前冲/群伤','new'),
 ('tiger.air',TIGER,'明确低空可用','new'),
 ('tiger.longzhu',TIGER,'当前菜单珑铸附加总攻击10%','new'),
 ('taotie.area',TAOTIE,'前方伤害定力','new'),
 ('taotie.instant',TAOTIE,'真实龙芒消费换瞬击增伤','new'),
 ('taotie.second',TAOTIE,'真命中后三秒单次连斩/不重复收费','new'),
 ('taotie.longzhu',TAOTIE,'当前菜单珑铸仅第一段范围+1米','new'),
 ('wolf.target',WOLF,'选中目标门槛及目标圆形群伤','new'),
 ('wolf.resource',WOLF,'实际施放根一次+5龙芒','new'),
 ('wolf.longzhu',WOLF,'当前菜单珑铸额外+5龙芒','new'),
 ('guihe.cleanse',GUIHE,'解控破定/压制中可用','new'),
 ('guihe.retreat',GUIHE,'固定后撤且免普通伤控','new'),
 ('guihe.launch',GUIHE,'周围目标击飞','new'),
 ('guihe.air',GUIHE,'明确低空可用','new'),
 ('feihong.wuchen',FEIHONG,'无尘不可被他人攻击/技能后退出','new'),
 ('feihong.speed',FEIHONG,'无尘小幅加速','new'),
 ('feihong.restore',FEIHONG,'8秒内快速回龙芒/退无尘同时停止','new'),
 ('passive.restore',PASSIVE,'随时间龙芒增长/无积压刷资源','new'),
 ('guard.stance',GUARD,'有限蓄力格挡姿态/可信正面格挡','new'),
 ('guard.counter',GUARD,'真实格挡成功后三秒二次反击10米内/控制','new'),
 ('guard.resource',GUARD,'格挡姿态真实受击每次10/最多30龙芒','new'),
 ('hualong.qisha',HUALONG_Q,'额外原已存支路：非玩家多斩/每刀1龙芒/龙威+1','new'),
 ('hualong.pojun',HUALONG_P,'额外原已存支路：每刀1龙芒/玩家越多越高/施放免控','new'),
 ('knack.60302',WOLF,'武曲定力伤害+20%','new'),
 ('knack.60303',WOLF,'七杀命中非玩家大幅增伤，每次施放命中额外回复5龙芒','new'),
 ('knack.60304',WOLF,'破军多目标降低寒蛟CD总最多5秒','new'),
 ('knack.60502',BAXIA,'武曲单体伤害+30%，唯一神威目标减少10%霸气','new'),
 ('knack.60503',BAXIA,'七杀原地/非玩家双倍','new'),
 ('knack.60504',BAXIA,'破军随目标数增伤，命中多个玩家回复50龙芒','new'),
 ('knack.60702',TAOTIE,'武曲单体伤害+20%','new'),
 ('knack.60703',TAOTIE,'七杀非玩家额外50%','new'),
 ('knack.60704',TAOTIE,'破军越多越高/每段多玩家返25龙芒/首段额外霸体','new'),
 ('knack.60902',TIGER,'武曲真命中有限二次短刀','new'),
 ('knack.60903',TIGER,'七杀二段长刀刺击无定力、非玩家高伤加龙威；二十层巨额伤害','new'),
 ('knack.60903_shared',XUAN,'玄武天绝·七杀短刀刺击共享虎翼七杀效果','new'),
 ('knack.60904',TIGER,'破军实际命中人数越多CD减最多4秒','new'),
 ('knack.61102',PULAO,'武曲调息时间减少3秒，由原字段64叠加一次','native_knack_semantics'),
 ('knack.61103',PULAO,'七杀100龙芒重击/仅非玩家4倍，裂蒲牢减20秒调息、玄武替换短刀；原控制回调待证','new'),
 ('knack.61104',PULAO,'破军随命中数增伤，命中多名玩家回50龙芒并减20秒调息','new'),
 ('knack.61202',FEIHONG,'武曲调息减少3秒，回复满定力','new'),
 ('knack.61203',FEIHONG,'七杀将无尘替换为20秒自身及全队非玩家伤害+20%','new'),
 ('knack.61204',FEIHONG,'破军8秒全队陌雾','new'))

def _key(c):return f"{c.get('root')}:{c.get('flow',0)}:{c.get('generation',0)}"
def _hit(c):return(c.get('hit')is True and type(c.get('damage'))is int and c['damage']>0 and type(c.get('target'))is int and c['target']>0 and type(c.get('killed'))is bool)
def _hostile(c):return(c.get('target_alive')is True and c.get('target_is_enemy')is True and type(c.get('target'))is int and c['target']>0 and type(c.get('target_generation'))is int and c['target_generation']>0)
def _count(c):
 n=c.get('target_count');return n if type(n)is int and n>=0 else None
def _action(d,root,kind,**kw):
 d.action(kind,**kw);d.actions[-1].update(source_root=root,trigger_root=d.root)
def _cd(d,root,delta=None):
 if root in d.profile.get('skills',()):d.cooldown(root,delta_ms=delta,reset=delta is None)
def _projected(d,gid,field):
 return any(r['id']==d.root and any(x.get('row_id')==gid and x.get('field')==field for x in r.get('_knack_semantics',{}).get('applied',()))for r in d.profile.get('resources',{}).get('rows',()))
def _control(d,target):
 d.action('control',target=target,control='knockdown',seconds=2,require_trusted_hostile=True,
  require_not_control_immune=True,native_animation_verified=False)
def _area(d,feature,shape='original_front'):
 d.action('attack_shape',shape=shape,replace_target_set=True,no_extra_damage=True,
  require_trusted_registry=True,fallback_radius_cm=500);d.handled.add(feature)
def more_target_multiplier(n):
 return 1+min(.5,.1*max(0,n-1))

def count_bonus(root,profile,n):
 from native_career_mechanic_state import selected_knack
 if n==1:
  for skill,group,factor,feature in ((BAXIA,11111012,1.3,'knack.60502'),(TAOTIE,11111033,1.2,'knack.60702')):
   if root==skill and selected_knack(profile,group):return feature,factor
 for skill,group,feature in ((BAXIA,11111010,'knack.60504'),(TAOTIE,11111034,'knack.60704'),(PULAO,11111025,'knack.61104')):
  if root==skill and selected_knack(profile,group):return feature,more_target_multiplier(n)
 return None,1.
def _more(d,n):
 if type(n)is int and n>1:d.modify('damage_multiplier',more_target_multiplier(n),operation='multiply')
def _short_window(d,root,target,generation,feature):
 selected=d.context.get('conglong_selected_target',target)
 if selected and selected!=target:return
 old=d.status('short_window:'+str(root))
 if not selected and old and old.get('cast_receipt')==_key(d.context):return
 required={'knack.60902':11111041,'knack.60903':11111040}[feature]
 d.set_status('short_window:'+str(root),3,target=target,target_generation=generation,feature=feature,required_group=required,cast_receipt=_key(d.context))
 d.handled.add(feature)
def _short(d):
 s=d.context.get('conglong_short_cast')or d.status('short_cast:'+_key(d.context))
 return s if s and s['receipt']==_key(d.context)and s['target']==d.context.get('target')and s['target_generation']==d.context.get('target_generation')else None
def _wuchen(d,source,seconds,fast=False):
 d.set_status('wuchen',seconds,origin=source,next_tick=d.now+1,fast=fast)
 _action(d,source,'targeting_lease',tag='conglong_wuchen',duration=seconds,
  untargetable_to_others=True,remove_on_skill=True)
 if fast:_action(d,source,'stat_lease',tag='conglong_wuchen_speed',duration=seconds,speed_multiplier=1.2)
def _clear_wuchen(d):
 old=d.remove_status('wuchen')
 if old:_action(d,old['origin'],'revoke_effect_lease',tags=['conglong_wuchen','conglong_wuchen_speed'])
 return old

def evaluate(event,profile,state,context):
 if profile.get('id')!=10:return None
 if event not in('cast','hit','incoming','tick','before_damage','reset'):raise ValueError('Unknown Conglong event')
 c=dict(context)
 if event=='tick'and not c.get('event_id'):c['event_id']='tick:'+str(math.floor(c['now']*1000))
 d=Draft(event,profile,state,c)
 if d.own.get('scope')!=list(d.scope):d.own.clear();d.own.update(statuses={},once=[],counters={},scope=list(d.scope));d.duplicate=False
 if d.duplicate:return d.finish()
 for family in FAMILIES:
  if sum(d.selected(g)for g in family)>1:raise ValueError('Exclusive Conglong forms')
 if event=='reset'or(event=='tick'and d.pair(0)[0]==0):
  d.own['statuses'].clear();d.own['counters'].clear();d.action('revoke_owned_effects',namespace='conglong');return d.finish()
 if event in('hit','incoming','before_damage')and d.pair(0)[0]==0:return d.finish()
 root=d.root;now=d.now;counts=d.own['counters']
 xuan_stab=root==XUAN and c.get('phase')==XUAN_QISHA and d.selected(11111023)
 if (event=='hit' and xuan_stab
     and _hostile(c) and (c.get('actual_attack_landed') is True or _hit(c))
     and d.once('xuan_stab_hit:'+_key(c))):
  d.change(9,10)
  _cd(d,FEIHONG,-2000)
  d.handled.update(('xuan.resource','xuan.longzhu'))
 if (event=='hit' and root==WOLF and d.selected(11111008) and c.get('target_is_player') is False
     and _hostile(c) and (c.get('actual_attack_landed') is True or _hit(c))
     and d.once('wolf_qisha_hit:'+_key(c))):
  d.change(9,5);d.handled.add('knack.60303')
 if(event=='hit'and root==TAOTIE and d.selected(11111034)and c.get('hit')is True
    and type(c.get('damage'))is int and c['damage']>=0 and type(c.get('killed'))is bool
    and c.get('target_is_player')is True and _hostile(c)
    and type(c.get('player_target_count'))is int and c['player_target_count']>1
    and d.once(f'taotie_pojun_gain:{_key(c)}:{c.get("phase")}:{c.get("ordinal")}')):
  d.change(9,25);d.handled.add('knack.60704')
  if not(c.get('conglong_second_cast')or d.status('taotie_second_cast')):d.set_status('taotie_armor',2)
 if(event=='hit' and (root==PULAO and d.selected(11111025) or root==BAXIA and d.selected(11111010)) and c.get('hit') is True
    and c.get('target_is_player') is True and _hostile(c) and c.get('player_target_count',0)>=2
    and d.once(('pulao_pojun_gain:' if root==PULAO else 'baxia_pojun_gain:')+_key(c))):
  d.change(9,50)
  if root==PULAO:_cd(d,PULAO,-20000);d.handled.add('knack.61104')
  else:d.handled.add('knack.60504')
 old_cd=[k for k in counts if k.startswith('cd:')]
 for key in sorted(old_cd)[:-128]:del counts[key]
 if event=='cast':
  if c.get('accepted')is not True:return d.finish()
  if d.pair(0)[0]==0:raise ValueError('Dead actor cannot cast')
  if root not in ROOTS+OPTIONAL_ROOTS or root==PASSIVE or root not in profile.get('skills',()):raise ValueError('Root not learned/passive')
  phase=c.get('phase',root)
  phase_key=':'+str(phase)if root in(KIRIN,XUAN)and phase in PHASES[root]else''
  if not d.once('cast:'+_key(c)+phase_key):return d.finish()
  if root in TARGETED:
   if not _hostile(c):raise ValueError('Selected owned living target required')
   d.handled.add({KIRIN:'kirin.target',XUAN:'xuan.target',WOLF:'wolf.target'}[root])
  if root==XUAN and d.selected(11111023):
   from native_conglong_description_source import xuan_stab_row
   d.action('cooldown_policy',skill=XUAN,length_ms=int(xuan_stab_row()['cdLength']))
  _clear_wuchen(d)
  if root in AIR and c.get('low_airborne')is True:d.modify('allow_low_airborne',1,operation='replace');d.handled.add({KIRIN:'kirin',HAN:'han',XUAN:'xuan',TIGER:'tiger',GUIHE:'guihe'}[root]+'.air')
  if root in(KIRIN,XUAN)and phase in PHASES[root]:
   index=PHASES[root].index(phase);gain=3 if root==KIRIN else(2,2,3,3)[index]
   if d.once('resource_phase:'+_key(c)+':'+str(phase)):
    if 'conglong_phase_resource'not in c.get('existing_effects',()):d.change(9,gain)
    d.handled.add('kirin.resource'if root==KIRIN else'xuan.resource')
  second=d.remove_status('taotie_second')if root==TAOTIE else None
  short=d.remove_status('short_window:'+str(root))if root==TIGER else None
  if root==WOLF and d.once('wolf_gain:'+_key(c)):
   gain=10
   if 'conglong_wolf_resource'not in c.get('existing_effects',()):d.change(9,gain)
   d.handled.add('wolf.resource')
   if gain==10:d.handled.add('wolf.longzhu')
  if second or short:
   lease=second or short
   if short and not d.selected(short['required_group']):raise ValueError('Original followup form changed')
   if not _hostile(c)or c['target']!=lease['target']or c['target_generation']!=lease['target_generation']:raise ValueError('Followup target changed')
   d.set_status('short_cast:'+_key(c)if short else'taotie_second_cast',2,receipt=_key(c),target=c['target'],target_generation=c['target_generation'])
   d.action('entry_branch',stage='short_stab'if short else'second_slash',reuse_root_cd=True,charge_again=False,
    original_child_verified=False,local_damage_source_root=root,replace_original_root_damage=True)
   d.handled.add(lease['feature']if short else'taotie.second')
  elif root==PULAO and d.selected(11111023):
   if c.get('target_is_player')is not False or not _hostile(c):raise ValueError('Pulao Qisha requires selected living nonplayer enemy')
   paid=c.get('paid_costs',{}).get(9,0)
   if type(paid)is not int or not 0<=paid<=100:raise ValueError('Invalid Pulao Qisha paid resource receipt')
   d.spend(9,100-paid)
   d.modify('cooldown_delta_ms',-20000)
   # 付款时封存到实际阶段的内部凭据；不是2秒增伤或玄武技能持续时间。
   d.set_status('pulao_qisha:'+_key(c),2,receipt=_key(c),resource_cost=100)
   d.handled.add('knack.61103')
  elif root in(BAXIA,PULAO,TAOTIE):
   paid=c.get('paid_costs',{}).get(9,0)
   if type(paid)is not int or paid<0:raise ValueError('Invalid paid resource receipt')
   requested=c.get('request_instant');available=d.pair(9)[0]>=max(0,30-paid)
   if requested is True and not available:raise ValueError('Insufficient Longmang for instant')
   if requested is not False and available:
    d.spend(9,max(0,30-paid));d.set_status('instant:'+_key(c),2,receipt=_key(c))
    d.modify('cast_time_multiplier',0,operation='replace')
    d.handled.add({BAXIA:'baxia',PULAO:'pulao',TAOTIE:'taotie'}[root]+'.instant')
  if not short and root in(HAN,GUIHE):
   d.action('cleanse',target=d.actor,control=True,broken_determination=True,usable_while_suppressed=True)
   d.action('movement',mode='retreat',distance_cm=624.8132319450378 if root==HAN else 700,direction='negative_owner_facing',require_terrain_validation=True,native_motion_if_available=True,no_second_displacement=True)
   d.modify('allow_while_suppressed',1,operation='replace');d.handled.add('han.cleanse'if root==HAN else'guihe.cleanse')
   if root==HAN:
    _wuchen(d,HAN,1.5);d.handled.add('han.wuchen')
   else:
    d.set_status('retreat_immunity',.8011490106582642)
    d.action('control_area',control='launch',seconds=2,radius_cm=600,require_trusted_registry=True,native_animation_verified=False)
    d.handled.update(('guihe.retreat','guihe.launch'))
  if root==TIGER and not short:
   d.action('movement',mode='rush_forward',distance_cm=1518.3041097521782,direction='owner_facing',require_terrain_validation=True,native_motion_if_available=True,no_second_displacement=True)
   d.handled.add('tiger.rush')
  if root in(BAXIA,TAOTIE)and not second:
   d.modify('range_add_cm',100);d.handled.add('baxia.longzhu'if root==BAXIA else'taotie.longzhu')
  if root==FEIHONG:
   if not d.selected(11111044):
    _wuchen(d,FEIHONG,8,True);d.handled.update(('feihong.wuchen','feihong.speed','feihong.restore'))
   if d.selected(11111045):
    if not _projected(d,11111045,64):_cd(d,FEIHONG,-3000)
    current,maximum=d.pair(3)
    d.change(3,maximum-current)
    d.handled.add('knack.61202')
   if d.selected(11111044):
    d.set_status('mowu_qisha',20)
    d.set_status('mowu_party',20,flow=c['flow'],generation=c['generation'],profile=profile_fingerprint(profile),variant='qisha')
    d.action('team_aura',duration=20,radius_cm=3000,nonplayer_damage_multiplier=1.2,
     require_authenticated_party=True,tag='conglong_mowu',do_not_stack_same_caster=True)
    d.handled.add('knack.61203')
   if d.selected(11111043):
    d.set_status('mowu_party',8,flow=c['flow'],generation=c['generation'],profile=profile_fingerprint(profile),variant='pojun')
    d.action('team_aura',duration=8,radius_cm=3000,untargetable_to_others=True,
     remove_on_skill=True,require_authenticated_party=True,tag='conglong_mowu')
    d.handled.add('knack.61204')
  if root==GUARD:
   counter=d.remove_status('guard_counter')
   if counter:
    if not _hostile(c)or type(c.get('distance_cm'))not in(int,float)or not 0<=c['distance_cm']<=1000:raise ValueError('Counter requires owned hostile within10m')
    d.remove_status('guard');d.action('entry_branch',stage='counter',reuse_root_cd=True,charge_again=False)
    d.action('counter_attack',target=c['target'],coefficient_from_root=TIGER,multiplier=1.,trigger_recursive=False)
    _control(d,c['target']);d.handled.add('guard.counter')
   else:
    if c.get('requested_stage')=='counter':raise ValueError('No successful guard window')
    d.set_status('guard',3,gained=0,cast_key=f'{root}:{c["generation"]}:{c["flow"]}');d.handled.add('guard.stance')
  from native_conglong_fusion import cast as fusion_cast
  fusion_cast(d)
  if root==BAXIA and d.selected(11111011):d.modify('disable_native_root_motion',1,operation='replace');d.handled.add('knack.60503')
 elif event=='before_damage':
  from native_conglong_fusion import before as fusion_before
  fusion_before(d)
  if root in(BASIC,BAXIA,PULAO,TAOTIE,TIGER,WOLF):
   _area(d,{BASIC:'basic.area',BAXIA:'baxia.area',PULAO:'pulao.area',TAOTIE:'taotie.area',TIGER:'tiger.rush',WOLF:'wolf.target'}[root],shape='target_circle'if root==WOLF else'original_front')
  instant=d.status('instant:'+_key(c))
  if instant and instant['receipt']==_key(c)and c.get('instant_damage_applied')is not True and not(root==PULAO and d.selected(11111023)):d.modify('damage_multiplier',1.5,operation='multiply')
  if root==PULAO and d.selected(11111023):
   paid=c.get('conglong_pulao_qisha_cast')or d.status('pulao_qisha:'+_key(c))
   if c.get('target_is_player')is False and paid and paid['receipt']==_key(c)and paid['resource_cost']==100:
    d.modify('damage_multiplier',4,operation='multiply')
   else:
    d.modify('damage_multiplier',0,operation='replace')
    d.modify('determination_multiplier',0,operation='replace')
   d.handled.add('knack.61103')
  if root==XUAN:
   hp=c.get('target_hp_before')
   if type(hp)in(tuple,list)and len(hp)==2 and all(type(x)is int for x in hp)and hp[1]>0 and 0<hp[0]*5<=hp[1]:
    if 'conglong_blood_execute'not in c.get('existing_effects',()):
     d.modify('damage_multiplier',2,operation='multiply');d.modify('force_crit',1,operation='replace')
    d.handled.add('xuan.execute')
  if root==TIGER and not _short(d):
   attack=c.get('total_attack')
   if type(attack)in(int,float)and math.isfinite(attack)and attack>=0:
    d.modify('damage_flat_add',math.floor(attack*.1));d.handled.add('tiger.longzhu')
  n=_count(c)
  if root in (BAXIA,TAOTIE,PULAO) and n is not None:
   feature,factor=count_bonus(root,profile,n)
   if feature:d.handled.add(feature)
   if factor!=1:d.modify('damage_multiplier',factor,operation='multiply')
  if c.get('target_is_player')is False:
   if root==WOLF and d.selected(11111008):
    d.modify('hp_damage_multiplier',POLICY_VALUES['wolf_qisha_nonplayer_multiplier'],operation='multiply')
    d.handled.add('knack.60303')
   for r,g,v,f in((BAXIA,11111011,2,'knack.60503'),(TAOTIE,11111032,1.5,'knack.60703')):
    if root==r and d.selected(g):d.modify('damage_multiplier',v,operation='multiply');d.handled.add(f)
  if root==WOLF and d.selected(11111009):d.modify('determination_multiplier',1.2,operation='multiply');d.handled.add('knack.60302')
  if (xuan_stab or root==TIGER and _short(d)) and d.selected(11111040):
   d.modify('determination_multiplier',0,operation='replace');d.handled.add('knack.60903')
   if xuan_stab:d.handled.add('knack.60903_shared')
   if c.get('target_is_player')is False:
    d.modify('damage_multiplier',2,operation='multiply')
    mark=d.status(LONGWEI)
    if mark and mark['layers']>=20:d.modify('damage_multiplier',5,operation='multiply')
  if root in OPTIONAL_ROOTS:
   if root not in profile.get('skills',()):raise ValueError('Optional original root not learned')
   if root==HUALONG_Q:
    if c.get('target_is_player')is not False:d.modify('damage_multiplier',0,operation='replace')
    d.handled.add('hualong.qisha')
   else:
    players=c.get('player_target_count')
    if type(players)is int and players>=0:_more(d,players)
    d.handled.add('hualong.pojun')
  if d.status('mowu_qisha')and c.get('target_is_player')is False and 'conglong_mowu_qisha'not in c.get('existing_effects',()):
   d.modify('damage_multiplier',1.2,operation='multiply');d.handled.add('knack.61203')
 elif event=='hit'and root==GUIHE and c.get('phase')==GUIHE:
  if d.once('guihe_actual_retreat:'+_key(c)):
   d.set_status('retreat_immunity',.8011490106582642)
 elif event=='hit'and _hit(c):
  if not d.once(f"hit:{_key(c)}:{c.get('phase')}:{c.get('ordinal')}:{c['target']}"):return d.finish()
  phase=c.get('phase');short=_short(d)
  if root==BASIC and phase in PHASES[BASIC]and d.once('basic_gain:'+_key(c)+':'+str(phase)):
   if 'conglong_phase_resource'not in c.get('existing_effects',()):d.change(9,(3,3,4)[PHASES[BASIC].index(phase)])
   d.handled.add('basic.resource')
   if phase==11115301:_cd(d,WOLF);d.handled.add('basic.wolf_reset')
  if root==XUAN:
   if c['killed']and c.get('target_is_elite')is True and d.once('xuan_elite:'+_key(c)):
    if 'conglong_blood_elite'not in c.get('existing_effects',()):d.heal(30);d.change(4,50);d.change(9,50);_cd(d,XUAN)
    d.handled.add('xuan.elite')
   if phase==11118411 and d.once('xuan_lz:'+_key(c)):_cd(d,FEIHONG,-2000);d.handled.add('xuan.longzhu')
  if root==TAOTIE and not(c.get('conglong_second_cast')or d.status('taotie_second_cast'))and _hostile(c):
   selected=c.get('conglong_selected_target',c['target']);old=d.status('taotie_second')
   if(selected==c['target']or not selected and(not old or old.get('cast_receipt')!=_key(c))):
    d.set_status('taotie_second',3,target=c['target'],target_generation=c['target_generation'],cast_receipt=_key(c));d.handled.add('taotie.second')
  if root==TIGER and(d.selected(11111041)or d.selected(11111040))and not short and _hostile(c):
   _short_window(d,TIGER,c['target'],c['target_generation'],'knack.60903'if d.selected(11111040)else'knack.60902')
  n=_count(c)
  for r,g,cap,base,target,f in((WOLF,11111006,5000,1000,HAN,'knack.60304'),(TIGER,11111042,4000,1000,TIGER,'knack.60904')):
   if root==r and d.selected(g)and n is not None:
    value=min(cap,max(0,n-1 if r==WOLF else n)*base);tag='cd:'+_key(c);old=counts.get(tag,0)
    if value>old:_cd(d,target,-(value-old));counts[tag]=value
    d.handled.add(f)
  if(d.selected(11111040)or root==HUALONG_Q)and type(c.get('target_generation'))is int:
   mark=d.status(LONGWEI)
   if (xuan_stab or root==TIGER and short) and c.get('target_is_player')is False:
    layers=mark['layers']if mark else 0
    layers=1 if not mark or layers>=20 else layers+int(root==TIGER)
    d.set_status(LONGWEI,20,layers=layers)
    d.handled.add('knack.60903')
    if xuan_stab:d.handled.add('knack.60903_shared')
   elif mark and _hostile(c) and (c.get('weapon_role')=='long_blade'or(root==HUALONG_Q and c.get('target_is_player')is False)):
    d.set_status(LONGWEI,20,layers=min(20,mark['layers']+1));d.handled.add('knack.60903')
  if root in OPTIONAL_ROOTS and phase in(11132003,11132007)and root in profile.get('skills',())and(root==HUALONG_P or c.get('target_is_player')is False):
   if d.once(f'hualong_gain:{_key(c)}:{phase}:{c.get("ordinal")}'):
    d.change(9,1);d.handled.add('hualong.qisha'if root==HUALONG_Q else'hualong.pojun')
 elif event=='incoming':
  if d.status('retreat_immunity'):
   if c.get('incoming_ordinary')is True:d.modify('incoming_damage_multiplier',0,operation='replace')
   if c.get('incoming_control_ordinary')is True:d.modify('immune_control',1,operation='replace')
   d.handled.add('guihe.retreat')
  if d.status('wuchen')and c.get('incoming_is_attack')is True and c.get('incoming_source_is_other')is True:
   d.modify('incoming_damage_multiplier',0,operation='replace');d.modify('untargetable',1,operation='replace');d.handled.add('feihong.wuchen')
  guard=d.status('guard');attack=(c.get('incoming_is_attack')is True and c.get('attacker_is_enemy')is True
   and type(c.get('attacker'))is int and c['attacker']>0 and c['attacker']!=d.actor)
  block=bool(guard and attack and c.get('incoming_unblockable')is not True and(c.get('block_success')is True or c.get('incoming_front')is True))
  if block:
   d.modify('incoming_damage_multiplier',0,operation='replace');d.modify('force_block',1,operation='replace')
   d.set_status('guard_counter',3);d.handled.update(('guard.stance','guard.counter'))
  damage=c.get('incoming_damage')
  if guard and attack and(block or(type(damage)is int and damage>0)):
   gain=min(10,30-guard['gained']);d.change(9,gain);d.own['statuses']['guard']['gained']=guard['gained']+gain
   d.handled.add('guard.resource')
  if d.status('taotie_armor')and c.get('incoming_control_ordinary')is True:
   d.modify('immune_control',1,operation='replace');d.handled.add('knack.60704')
 elif event=='tick':
  due=counts.setdefault('next_restore',now+1)
  if now>=due:
   if PASSIVE in profile.get('skills',())and 'conglong_passive_resource'not in c.get('existing_effects',()):d.change(9,1);d.handled.add('passive.restore')
   counts['next_restore']=now+1
  w=d.status('wuchen')
  if w and w['fast']and now>=w['next_tick']:
   if 'conglong_feihong_resource'not in c.get('existing_effects',()):d.change(9,10)
   d.own['statuses']['wuchen']['next_tick']=now+1;d.handled.add('feihong.restore')
 return d.finish()

def feature_matrix():
 return [dict(feature=f,root=r,description=t,owner=o,status='pure_candidate_owner_adapter_pending'if o=='new'else'delegated_existing_owner_not_reverified',runtime_verified=False)for f,r,t,o in FEATURES]
