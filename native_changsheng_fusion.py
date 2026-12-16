"""幻灵斩尘当前原文，沿已存被替换技能阶段与原凤灵范围增量。"""
import copy

QISHA=11150405;POJUN=11150411;ROOTS=(QISHA,POJUN)
LOCAL_RULES=dict(additional_player_damage=.1,maximum_player_bonus=.5,
 extra_fengyi_per_player=5,maximum_extra_fengyi=25)
POLICY=('LOCAL 沿现有融合proxy11150402起手和11150403/04两正伤害阶段，保留原CD18秒及原阶段时序；'
 '凤灵范围沿原被替换拂花PreCast：03长+500/宽+200，04长+600/宽+400；'
 '每个实际正伤害阶段按当时姿态判定，非凤灵回1凤仪、同段多目标一次，凤灵到期恢复普通范围；七杀对非玩家2.7倍；'
 '破军每多1玩家增伤10%上限50%，多玩家额外每人5凤仪上限25、同施放一次；'
 '原影子实体/独立动作和敌方玩家生产路径仍待验证')


def selected(profile):
 f=profile.get('_fusion',{})
 return f.get('target')if f.get('effective_serial')and f.get('target')in ROOTS and f['target']in profile['skills']else None


def proxy_member(e,root,child):
 if e.profile['id']!=12 or selected(e.profile)!=root or child not in(11150402,11150403,11150404):return False
 from native_fusion import binding
 source=binding(e.profile['_fusion']['effective_serial'],12);entry=e.data['entries'].get(root,{})
 return bool(source['target']==root and source['source_skills']==[11150401,11152001]
  and source['cast_plan']['stages']==[11150402,11150403,11150404]and entry.get('mode')=='proxy_sequence'
  and entry.get('stages')==source['cast_plan']['stages']and entry.get('source_skills')==source['source_skills'])


def cast(d):
 if d.root in ROOTS:
  if selected(d.profile)!=d.root:raise ValueError('实际已选幻灵斩尘融合根必需')
  d.action('shadow_place',source_root=d.root,policy='LOCAL融合本次施放固定影子，原index0模型/真实地形与发送确认，最长5秒')


def before(d):
 if d.root==QISHA:
  d.modify('damage_multiplier',2.7 if d.context.get('target_is_player')is False else 0.,operation='multiply')
 elif d.root==POJUN:
  n=d.context.get('player_target_count')
  if type(n)is int and n>1:d.modify('damage_multiplier',1+min(.5,.1*(n-1)),operation='multiply')


def hit(d):
 if d.root not in ROOTS or d.context.get('hit')is not True or d.context.get('damage',0)<=0:return
 from native_changsheng_mechanics import _key,_multi_gain
 if d.context.get('phase')not in(11150403,11150404):return
 if not d.status('fengling')and d.once('fusion_fengyi:'+_key(d)+':'+str(d.context['ordinal'])):d.change(9,1)
 if d.root==POJUN and not d.status('fengling'):_multi_gain(d,'fusion_player_bonus')


def adapt(e,plan,context):
 if e.profile['id']!=12 or plan['spell']not in ROOTS:return plan
 root=plan['spell']
 if selected(e.profile)!=root:raise ValueError('实际已选幻灵斩尘必需')
 if [s['skill']for s in plan['stages']]!=[11150402,11150403,11150404]:raise ValueError('原幻灵代理阶段来源改变')
 from native_career_missing_selection import _fengling
 from native_changsheng_current_source import MARKER,POLICY as RANGE_POLICY
 out=copy.deepcopy(plan);stance=_fengling(e,tuple(context['scope']))
 for stage in out['stages']:
  sid=stage['skill'];row=stage['row']
  stage['career_actual_phase_precast_required']=True
  if sid==11150402:continue
  stage['semantic_ordinal']=1 if sid==11150403 else 2
  if stance:
   distance,width=(500,200)if sid==11150403 else(600,400);s=row['selection'];before=copy.deepcopy(s)
   s['range']+=distance
   if s['distanceMax']>0:s['distanceMax']+=distance
   row[MARKER]=dict(root=root,skill=sid,before=before,distance=distance,width=width,policy=RANGE_POLICY)
 return out


def phase_row(e,row,root,scope):
 if e.profile['id']!=12 or root not in ROOTS:return row
 from native_career_missing_selection import _fengling
 from native_changsheng_current_source import MARKER
 if MARKER in row and not _fengling(e,scope):
  row['selection']=row[MARKER]['before'];row.pop(MARKER)
 return row


def phase_facts(e,facts):
 if e.profile['id']!=12 or facts['root']not in ROOTS:return facts
 from native_career_missing_selection import _fengling
 return dict(facts,huanling_fengling=_fengling(e,tuple(facts['scope'])))


def validate_phase(p):
 if p.controller.profile['id']!=12 or p.issued['root']not in ROOTS:return
 from native_career_missing_selection import _fengling
 if p.facts['huanling_fengling']!=_fengling(p.controller,p.scope):raise ValueError('幻灵姿态在本段结算前改变，须重新报价')
