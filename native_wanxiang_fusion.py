"""墨藏千峰两姿态，真实队伍盾/治疗沿原付款与接收Store。"""
import copy,math

QISHA=11163001;POJUN=11163101;ROOTS=(QISHA,POJUN)
LOCAL_RULES=dict(shield_max_hp_percent=20,shield_seconds=25,biluo_seconds=4,biluo_tick_max_hp_percent=2,
 party_radius_cm=3000,control_radius_cm=600,control_seconds=2)
POLICY=('LOCAL 队伍护盾沿原画阵初盾最大HP20%、持续25秒，半径3000cm；融合碧落沿已验证4秒每秒2%HP，'
 '无需额外20文墨、不原地吟唱、其他技能不打断；其原非玩家减伤50%持续4秒，免控使用融合明确2/6秒；'
 '赴心提高治疗上限20%，强化低于50%再乘1.5；原生表现/真实敌对玩家条款仍未验')


def selected(profile):
 f=profile.get('_fusion',{})
 return f.get('target')if f.get('effective_serial')and f.get('target')in ROOTS and f['target']in profile['skills']else None


def cast(d,healing):
 from native_wanxiang_mechanics import _key,_fuxin,_party,_shield,GUARD,GUAN
 if d.root==GUAN and selected(d.profile)==QISHA:
  reach=1300 if d.context.get('target_is_player')is False else 700
  if d.context['distance_cm']>reach or d.context['target_position'][3]!=d.context['position'][3]:raise ValueError('融合贯军目标超出实际施放范围或层级')
  d.remove_status('guan_second');d.actions=[a for a in d.actions if not(a.get('source_root')==GUAN and a['kind']in('movement','entry_branch'))]
  d.action('set_cooldown',skill=GUAN,total_ms=15000)
 if d.root not in ROOTS:return
 if selected(d.profile)!=d.root:raise ValueError('实际已选择墨藏千峰必需')
 mult,enhanced=_fuxin(d,.2);end=d.now+25
 d.change(9,50);d.change(10,4 if healing or d.root==QISHA else 1)
 d.set_status('qiankun',25.251,next_tick=d.now+1,end_at=end,receipt=_key(d.context),fusion=True,healing=healing)
 seconds=6 if healing and d.root==POJUN else 2
 d.set_status('core_armor',seconds);d.action('superarmor_request',seconds=seconds,feature='moqian.armor')
 d.action('control_area',control='launch',seconds=2,radius_cm=600,require_trusted_registry=True,native_animation_verified=False)
 if healing:
  d.action('set_cooldown',skill=d.root,total_ms=40000)
  d.action('allow_controlled_cast',feature='moqian.healing_controlled',states=['suppression'])
  d.modify('allow_while_suppressed',1,operation='replace')
  d.set_status('biluo',4.251,next_tick=d.now+1,end_at=d.now+4,multiplier=mult,enhanced=enhanced,stage=0,receipt=_key(d.context),fusion=True)
 else:
  if d.root==QISHA:
   for p in _party(d):_shield(d,p,math.floor(p['hp'][1]*.2*mult),25,_key(d.context)+':fusion:'+str(p['actor']),source_root=d.root)
   if d.selected(11414100):d.cooldown(GUARD,reset=True)


def active(state,now):
 q=(state or{}).get('career_semantics',{}).get('13',{}).get('statuses',{}).get('qiankun')
 return q if q and q.get('fusion')and now<q['end_at']else None


def before(d):
 q=d.status('qiankun')
 if q and q.get('fusion')and q['source']==QISHA and not q['healing']and d.now<q['end_at']:
  d.modify('damage_multiplier',0. if d.context.get('target_is_player')is True else 1.15 if d.context.get('target_is_player')is False else 1.,operation='multiply')


def hit(d):
 from native_wanxiang_mechanics import GUAN,_key
 if d.root==GUAN and selected(d.profile)==QISHA:
  d.remove_status('guan_second')
  if d.context.get('target_is_player')is False and d.once('fusion_guan:'+_key(d.context)):d.change(10,1)


def adapt(e,plan,context):
 if e.profile['id']!=13 or selected(e.profile)!=QISHA or plan['spell']!=11160901:return plan
 out=copy.deepcopy(plan);out['stages']=[s for s in out['stages']if s['skill']==11160902]
 if len(out['stages'])!=1:raise ValueError('贯军七杀须沿原第一段11160902')
 for s in out['stages']:
  if context.get('target_is_player')is False:s['row']['selection']['distanceMax']=1300
 return out


def damage_stamp(e,state,now):
 q=active(state,now)if e.profile['id']==13 else None
 return(q['source'],q['receipt'],q['healing'],q['end_at'])if q else None


def facts(e,facts,state):
 if e.profile['id']!=13:return facts
 return dict(facts,moqian_damage_source=damage_stamp(e,state,facts['now']))


def validate_phase(p):
 if 'moqian_damage_source'in p.facts and p.facts['moqian_damage_source']!=damage_stamp(p.controller,p.controller.state,p.controller.clock()):
  raise ValueError('墨藏千峰伤害来源在提交前已改变')


def derived(e,state,now,values):
 stamp=damage_stamp(e,state,now)
 if not stamp or stamp[0]!=QISHA or stamp[2]:return values,{}
 out=dict(values);out['damage_multiplier']=out.get('damage_multiplier',1)*1.15
 return out,dict(moqian_derived_stamp=stamp)


def validate_proposal(p):
 for q in p.quotes:
  stamp=q['damage_plan'].get('moqian_derived_stamp')
  if stamp and stamp!=damage_stamp(p.controller,p.controller.state,p.controller.clock()):raise ValueError('墨藏千峰追加伤害来源已改变')
 if p.controller.profile['id']!=13:return
 before=(p.before_state or{}).get('career_semantics',{}).get('13',{}).get('statuses',{})
 after=p.state.get('career_semantics',{}).get('13',{}).get('statuses',{})
 for tag in('qiankun','biluo'):
  old=before.get(tag);new=after.get(tag)
  if old and new and old.get('fusion')and new.get('next_tick',0)>old['next_tick']and p.controller.clock()>old['end_at']+.25:
   raise ValueError('墨藏千峰周期效果在提交前已结束')
