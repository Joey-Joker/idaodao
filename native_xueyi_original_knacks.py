"""Human-authorized original Huanxue three forms,merged into original Plan.

Current UI wrongly names another career's short blade. Exact canonical
physical11241008/07/06 tips replace that contract,not the learned selection.
No writer/actor/native call/extra attack/resource charge is introduced.
"""
from dataclasses import replace
import json,math
from native_career_mechanic_state import Draft
from native_career_knack_text import contract

ROOT=11141047;WEIMAN=11141022
FORMS={11241008:61502,11241007:61503,11241006:61504}
POLICY='human-authorized-source-qualified-original-Huanxue-three-forms-v1'
LOCAL_EXTRA_DINGLI_MULTIPLIER=1.0
# Original text says提高,not a recovered percentage. Existing damage->Dingli
# arithmetic already grows when HPdamage grows1.5;do not multiply again2.25.
def _blob(v):return json.dumps(v,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False)
def _form(profile):
 groups=[g for g in profile.get('_knack_deco_groups',())if g in FORMS]
 if len(groups)>1:raise ValueError('Huanxue original forms are mutually exclusive selected choices')
 if not groups:return None
 group=groups[0];row=contract(FORMS[group],11)
 if row is None or row['group']!=group or ROOT not in profile.get('skills',()):raise ValueError('Exact original same-career Huanxue source required')
 return group,row

def apply(event,profile,state,context,base_plan):
 """Builder.add after base evaluate,before its original validate/install."""
 if(base_plan is None or profile.get('_description_semantics_enabled')is not True or profile.get('id')!=11
    or context.get('root')!=ROOT or event not in('cast','before_damage','hit')or base_plan.duplicate
    or context.get('derived_event')is True or context.get('career_derived_event')is True):return base_plan
 form=_form(profile)
 if form is None:return base_plan
 base_plan.validate(profile,state,context);group,row=form
 after=base_plan.install(state);ctx=dict(context,powers=dict(context['powers']))
 ctx['powers'].update(base_plan.power_changes())
 d=Draft('original_huanxue:'+event,profile,after,ctx)
 if not d.selected(group):raise ValueError('Original Huanxue physical form is not committed')
 d.handled.add('original_huanxue.contract:'+str(group))
 if event=='before_damage'and group==11241007 and context.get('target_is_player')is False:
  d.modify('damage_multiplier',1.5,operation='multiply')
  d.handled.add('original_huanxue.qisha_original_damage50_Dingli_via_existing_HP_formula_no_extra_multiplier')
 elif event=='hit'and context.get('hit')is True:
  damage=context.get('damage');target=context.get('target')
  if(type(damage)not in(int,float)or not math.isfinite(damage)or damage<=0 or type(target)is not int or target<=0):return base_plan
  if type(context.get('target_generation'))is not int or context['target_generation']<=0:
   d.action('requires_fact',fact='target_generation',effect='original_huanxue_hit_condition_not_fabricated')
   plan=d.finish()
   return replace(base_plan,after_namespace=plan.after_namespace,actions_blob=_blob([*base_plan.actions,*plan.actions]),handled=tuple(sorted(set((*base_plan.handled,*plan.handled)))))
  key=f'{context.get("generation")}:{context.get("flow")}:{context.get("ordinal")}:{target}:{context.get("target_generation")}'
  if group==11241008 and context.get('target_broken')is True and d.once('original_huanxue.disorder:'+key):
   d.action('target_status_request',target=target,status='true_qi_disorder',deny_qinggong=True,seconds=2,
    source_physical_id=group,source_text_sha256=row['canonical_tail_sha256'],policy=POLICY,native_status_icon_verified=False)
   d.handled.add('original_huanxue.wuqu_disorder2')
  elif group==11241007 and context.get('target_is_player')is False and d.once('original_huanxue.npc_reset:'+key):
   if WEIMAN in profile['skills']:d.cooldown(WEIMAN,reset=True);d.handled.add('original_huanxue.qisha_npc_reset')
  elif group==11241006 and context.get('killed')is True and d.once('original_huanxue.killed_reset:'+key):
   if WEIMAN in profile['skills']:d.cooldown(WEIMAN,reset=True);d.handled.add('original_huanxue.pojun_kill_reset')
 plan=d.finish();modifiers=dict(base_plan.modifiers)
 for key,value in plan.modifiers.items():
  if key=='dingli_damage_multiplier':
   aliases=[k for k in('dingli_multiplier','dingli_damage_multiplier','determination_multiplier')if k in modifiers]
   if len(aliases)>1:raise ValueError('Huanxue original Dingli multiplier aliases ambiguous')
   key=aliases[0]if aliases else key
  modifiers[key]=modifiers.get(key,1)*value
 # Suppress only the now-authorized malformed-text diagnostic. Retain every
 # unrelated base control/resource/sister request and its explicit limits.
 actions=[a for a in base_plan.actions if not(a.get('kind')=='defer_mechanic'and a.get('feature')=='huanxue.knack_text_conflict')]
 actions.extend(plan.actions)
 if plan.power_changes():raise ValueError('Original Huanxue forms cannot create a second resource cost/gain')
 return replace(base_plan,after_namespace=plan.after_namespace,actions_blob=_blob(actions),modifiers_blob=_blob(modifiers),
   handled=tuple(sorted(set((*base_plan.handled,*plan.handled)))))
