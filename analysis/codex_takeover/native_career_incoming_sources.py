"""Causal provenance only; never change resources, conditions or targets.

NPC incoming event root is an attack identity, not the learned career skill.
Mappings follow the original creator of each exercised guard/derived status.
Unknown families remain unmodified for the strict owner to reject/defer.
"""
DERIVED={0:{'counter_damage':18110001,'shangshan_pursuit':18110001},
 3:{'drunken_counter_pending':13110001},8:{'counter_pending':19191001},
 11:{'guard_follow':11141032},12:{'guard_retreat':11151301,'fengling':11151101}}

def _source(d,a):
 c=d.profile['id'];f=a.get('feature','');k=a['kind']
 explicit=a.get('cause_skill',a.get('original_source_root'))
 if explicit in d.profile.get('skills',()):return explicit
 if c==0:
  if f.startswith('shangshan.'):return 18110001
  if f.startswith('liyuan.'):return 18106001
 elif c==1:
  if d.status('wuhen')or k=='counter_skill_request':return 16102001
 elif c==3:
  if k=='control_immunity_request':return 13106001
  if k=='superarmor_request':return 13108001
  if k in('requires_fact','sequence_request','area_multiplier_request')and(d.status('drinking_parry')or d.status('drunken_counter_pending')):return 13110001
 elif c==4:
  if f.startswith('baoyu.'):return 14103001
  if f.startswith('substitute.'):return 14111001
 elif c==8:
  if k=='end_sequence_control_immunity'and a.get('cast_key'):
   value=a['cast_key'].split(':')[0]
   if value.isdecimal()and int(value)in(19130001,19108001,19191001):return int(value)
  if k=='requires_fact'and d.status('parry'):return 19191001
 elif c==9:
  for prefix,r in(('guiqu.',20006001),('huajian.',20012001),('tiandi.',20009001)):
   if f.startswith(prefix):return r
 elif c==11:
  if f.startswith('cleanse.'):return 11141076
  if f.startswith('weiman.'):return 11141022
  if f.startswith('guard.'):return 11141032
 elif c==12:
  if k=='end_sequence_control_immunity':
   return {'expired_core_pending':11151101,'expired_high_channel':11151601,
    'expired_burst_armor':11150401}.get(a.get('reason'))
  if k=='shadow_remove'and a.get('reason')=='actual_expiry':return 11152001
  if k=='end_stance'and a.get('stance')=='fengling':return 11151101
  if k=='requires_fact'and d.status('guard'):return 11151301
 return None

def finish(d):
 if not d.duplicate:
  learned=d.profile.get('skills',())
  # Persist causal owners even when the original activation settled on tick0
  # or an incoming NPC event. Do not touch expiry/dedup/resource fields.
  for tag,root in DERIVED.get(d.profile['id'],{}).items():
   status=d.own['statuses'].get(tag)
   if status is not None and root in learned:status['source']=root
  activation=d.profile['id']==12 and any(a['kind']=='buff_lease_request'and a.get('buff_id')==260002 for a in d.actions)
  for a in d.actions:
   root=None
   if activation and(a['kind']=='buff_lease_request'and a.get('buff_id')==260002
      or a['kind']=='stat_lease'and a.get('tag')=='fengling_sword_flight'
      or a['kind']=='control'and a.get('control')=='airborne'and a.get('target')=='nearby'
      or a['kind']=='cooldown'and a.get('skill')in(11150101,11150401)
      or a['kind']=='cooldown_alias'and a.get('root')in(11150101,11150401)
      or a['kind']=='requires_fact'and a.get('fact')=='in_combat'):
    root=11151101
   elif d.event=='incoming':root=_source(d,a)
   if root is not None and root in learned:
    a['source_root']=root;a['trigger_root']=d.root
 return d.finish()
