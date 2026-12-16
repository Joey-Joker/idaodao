"""万象真实队伍治疗与护盾，接收角色自己的原Store结算。"""
import copy,math
from native_raid_team import RaidTeam
from native_career_mechanic_state import profile_fingerprint
from native_tianxiang_team_source import peers,_scope
from native_career_sequence import _sha
import native_wanxiang_mechanics as w

KEY='wanxiang_team_deliveries';ACK='wanxiang_team_received';SHIELDS='wanxiang_team_shields';MARK='wanxiang_party_mark'
POLICY='LOCAL authenticated same-party/map/instance/layer3000cm;receiver-owned Store;fresh1s;current delivery only;no catchup'

def enabled(e):return e.profile.get('_description_semantics_enabled')is True and e.profile['id']==13

def friend_target(owner,e,root,actor,flow):
 if not enabled(e)or root not in(w.DIANTAI,w.RANQING):return None
 if not actor and flow is not None:
  cast=owner.casts.get((root,flow))
  if cast:actor=cast['request']['selected_target_id']
 if not actor:return None
 sample=owner._sample()
 if not sample:return None
 pos=tuple(sample[0])if getattr(owner,'context',None)else(*sample['physical_position'],sample['position'][3])
 team=getattr(owner.c,'team',None)
 if type(team)is not RaidTeam or not team.own_membership()[0]:return None
 if actor==e.actor:
  hp=tuple(owner.store.state.powers[0]);return dict(actor=actor,position=pos,hp=hp,generation=id(e),is_real_party=True,alive=hp[0]>0,source=POLICY)
 for p in peers(owner,e,_scope(owner,e),pos):
  if p['scope'][0]==actor and p['hp'][0]>0 and math.dist(pos[:3],p['position'][:3])<=3000:
   return dict(actor=actor,position=tuple(p['position']),hp=tuple(p['hp']),generation=p['generation'],is_real_party=True,alive=True,source=POLICY)
 return None

def _winner(owner,e,context,state):
 from native_career_event_read import get
 view=get(e,context)
 if view is not None:
  from native_career_event_team_source import admit
  admit(view.window.team_source)
  return None
 team=getattr(owner.c,'team',None)
 if type(team)is not RaidTeam or team.detached:return None
 reg=team.registry
 with reg.lock:
  actual=reg._peer(team.lease,owner=True);room=reg.rooms.get(actual.team_id)
  if room is None:return None
  mark=getattr(reg,'_wanxiang_mark_claims',{}).get(room.team_id)
  if not mark or context['now']>=mark['until']:return None
  source=reg.peers.get(mark['source_lease'])
  if(not source or not source.ready or source.team_id!=room.team_id or source.connection.fileno()<0
   or(source.lease.actor,source.member['map_id'],source.scene,source.member.get('instance',0))!=tuple(mark['scope'])):return None
  published=(state or{}).get('status',{}).get(MARK)if mark['source_actor']==e.actor else(source.combat or{}).get(MARK)
  if published!={k:v for k,v in mark.items()if k!='source_lease'}:return None
  if mark['source_actor']==e.actor and not _paid(owner,e,mark,context['scope']):return None
  if mark['scope'][1]!=context['scope'][1]or mark['scope'][3]!=context['scope'][3]:return None
  if e.actor==mark['target']and tuple(mark['target_scope'])!=tuple(context['scope']):return None
  return copy.deepcopy(mark)

def facts(owner,e,context):
 if not enabled(e):return context
 out=copy.deepcopy(context);team=getattr(owner.c,'team',None)
 if type(team)is not RaidTeam or not team.own_membership()[0]:return out
 rows=list(out['trusted_party']);scope=tuple(out['scope']);pos=out['position']
 for p in peers(owner,e,scope,pos,context=context):
  rows.append(dict(actor=p['scope'][0],scope=(p['scope'][0],*scope[1:]),peer_scope=tuple(p['scope']),lease_token=p['lease_token'],
   generation=p['generation'],hp=tuple(p['hp']),position=tuple(p['position']),is_party=True,is_team_member=True,alive=p['hp'][0]>0,distance_cm=math.dist(pos[:3],p['position'][:3])))
 out.update(trusted_party=rows,party_members=copy.deepcopy(rows),team=copy.deepcopy(rows),actual_wanxiang_team_owner=True)
 from native_career_event_read import values
 state,_,_=values(e,out)
 mark=_winner(owner,e,out,state or{})
 if mark:out['qinran_claim']={k:mark[k]for k in('source_actor','party_id','target','target_generation','claim_serial')}
 return out

def _origin(e,a,c):
 if c['root']:return {k:c[k]for k in('root','flow','generation')}
 from native_career_event_read import values
 state,_,_=values(e,c)
 statuses=state['career_semantics']['13']['statuses']
 from native_wanxiang_fusion import ROOTS
 tag='ranqing:'+str(a['target'])if a['source_root']==w.RANQING else'biluo'if a['source_root']in(w.BILUO,*ROOTS)else'ward_channel'
 source=tag in statuses and statuses[tag]
 if not source:raise ValueError('万象周期效果缺少原已支付施放来源')
 root,flow,generation=map(int,source['receipt'].split(':'));return dict(root=root,flow=flow,generation=generation)

def route(e,actions,state,context):
 if not enabled(e):return actions
 return [dict(a,kind='wanxiang_team_delivery',delivery_kind=a['kind'])if a['kind']in('heal_target','shield_target')and a['target']!=e.actor else a for a in actions]

def effect(e,a,state,c):
 if not enabled(e):return None
 kind=a['kind'];root=a.get('source_root')
 if kind=='interrupt_channel'and root in(w.BILUO,w.WARD):
  leases=state.get('status',{}).get('career_effect_leases',{})
  for tag,row in list(leases.items()):
   if row['source']==root and row['kind']=='superarmor':del leases[tag]
  return dict(kind=kind,source_root=root)
 if kind=='party_mark_replace':
  target=next(p for p in c['trusted_party']if p['actor']==a['target'])
  state.setdefault('status',{})[MARK]=dict(source_actor=e.actor,party_id=a['party_id'],target=a['target'],target_generation=a['target_generation'],
   claim_serial=c['generation'],scope=tuple(c['scope']),profile=profile_fingerprint(e.profile),created=c['now'],until=c['now']+1800,
   source={k:c[k]for k in('root','flow','generation')},enhanced=a['healing_received_multiplier']==1.3,
   target_scope=tuple(c['scope'])if target['actor']==e.actor else target['peer_scope'],policy='LOCAL latest committed scoped party mark wins;30min')
  return dict(kind=kind,source_root=root,target=a['target'])
 if kind=='require_party_mark_claim':
  if any(c.get('qinran_claim',{}).get(k)!=a[k]for k in('source_actor','party_id','target','target_generation','claim_serial')):raise ValueError('沁染印记当前小队来源已改变')
  return dict(kind=kind,source_root=root,claim=copy.deepcopy(c['qinran_claim']))
 if kind!='wanxiang_team_delivery':return None
 p=next((p for p in c['trusted_party']if p['actor']==a['target']),None)
 if(p is None or'lease_token'not in p or p['generation']!=a['target_generation']or tuple(p['hp'])!=tuple(a['expected_hp'])or not p['alive']):
  raise ValueError('万象治疗/盾必须对应真实队友本次HP及连接生命期')
 source=_origin(e,a,c);key=_sha((e.actor,c['scope'],c['event_id'],root,p['actor'],a.get('tag'),kind));rows=state.setdefault('status',{}).setdefault(KEY,{})
 for old,v in list(rows.items()):
  if c['now']>=v['until']:del rows[old]
 if len(rows)>=256:raise ValueError('万象未交付治疗/护盾数量超限')
 rows[key]=dict(key=key,root=root,source=source,scope=tuple(c['scope']),profile=profile_fingerprint(e.profile),target=p['actor'],target_scope=p['peer_scope'],
  target_generation=p['generation'],target_lease=p['lease_token'],expected_hp=tuple(p['hp']),maximum=p['hp'][1],amount=a['amount'],
  kind='shield'if a['delivery_kind']=='shield_target'else'heal',shield_until=c['now']+a['duration']if a['delivery_kind']=='shield_target'else 0,
  created=c['now'],until=c['now']+(1 if c['root']==0 else 5),origin=c['position'],radius=3000,policy=POLICY)
 return dict(kind=kind,source_root=root,target=p['actor'],key=key,delivery='recipient original Store')

def record_cast(p):
 e=p.action.controller
 if not enabled(e):return
 from native_career_cast_bridge import Commit,_SEAL
 if type(p)is not Commit or p.seal is not _SEAL or p.action.token not in e._career_action_installed:raise ValueError('万象来源须为已成功Store的原Cast')
 c=p.cast.mechanic_context
 from native_wanxiang_fusion import ROOTS
 if c['root']not in(w.DIANTAI,w.RANQING,w.BILUO,w.WARD,*ROOTS):return
 ledger=getattr(e,'_wanxiang_paid_casts',None)
 if ledger is None:ledger={};e._wanxiang_paid_casts=ledger
 for key,old in list(ledger.items()):
  if e.clock()>=old['until']:del ledger[key]
 ledger[(c['root'],c['flow'],c['generation'])]=dict(owner=p.action.owner,scope=tuple(c['scope']),profile=profile_fingerprint(e.profile),until=e.clock()+1801)
 mark=e.state.get('status',{}).get(MARK)
 if c['root']==w.DIANTAI and mark and mark['source']=={k:c[k]for k in('root','flow','generation')}:
  team=p.action.owner.c.team;reg=team.registry
  with reg.lock:
   peer=reg._peer(team.lease,owner=True);claims=getattr(reg,'_wanxiang_mark_claims',None)
   if claims is None:claims={};reg._wanxiang_mark_claims=claims
   for key,old in list(claims.items()):
    if key not in reg.rooms or e.clock()>=old['until']:del claims[key]
   claims[peer.team_id]=dict(copy.deepcopy(mark),source_lease=team.lease.token)

def _paid(owner,e,row,scope):
 s=row['source'];r=getattr(e,'_wanxiang_paid_casts',{}).get((s['root'],s['flow'],s['generation']))
 return bool(r and r['owner']is owner and r['scope']==tuple(scope)and r['profile']==profile_fingerprint(e.profile)and e.clock()<r['until'])

def publish(c,e,value):
 if not enabled(e)or e.scope!=value['scope']:return value
 from native_career_tick_owner import _owner
 owner=_owner(e)
 if owner is None or owner.c is not c or not owner.active():return value
 status=e.state.get('status',{})
 for row in status.get(KEY,{}).values():
  if row['scope']==value['scope']and row['profile']==profile_fingerprint(e.profile)and e.clock()<row['until']and _paid(owner,e,row,value['scope']):
   value.setdefault(KEY,[]).append(copy.deepcopy(row))
 mark=status.get(MARK)
 if mark and mark['scope']==value['scope']and e.clock()<mark['until']and _paid(owner,e,mark,value['scope']):value[MARK]=copy.deepcopy(mark)
 return value

def deliveries(owner,e,c):
 team=getattr(owner.c,'team',None);rows=[]
 if type(team)is not RaidTeam:return ()
 for p in peers(owner,e,c['scope'],c['position'],context=c):
  if p['hp'][0]<=0:continue
  for r in p.get(KEY,()):
   if(r['target']==e.actor and r['target_lease']==team.lease.token and r['target_generation']==id(e)and tuple(r['target_scope'])==tuple(c['scope'])
    and r['created']<=c['now']<r['until']and math.dist(r['origin'][:3],c['position'][:3])<=r['radius']):rows.append(dict(r,source_lease=p['lease_token']))
 return tuple(rows)

def tick(owner,e,c,state,changes):
 current=deliveries(owner,e,c);mark=_winner(owner,e,c,state);prior=state.get('status',{})
 if not current and not mark and not any(prior.get(k)for k in(SHIELDS,'wanxiang_received_mark')):return state,{}
 out=copy.deepcopy(state);status=out.setdefault('status',{});seen=status.setdefault(ACK,{})
 hp=tuple(changes.get(0,c['powers'][0]));cur,mx=hp;used=[]
 shields=status.setdefault(SHIELDS,{})
 for key,row in list(shields.items()):
  if c['now']>=row['until']:del shields[key]
 if mark and mark['enhanced']and e.actor in(mark['source_actor'],mark['target']):status['wanxiang_received_mark']=copy.deepcopy(mark)
 else:status.pop('wanxiang_received_mark',None)
 for row in current:
  if row['key']in seen or cur<=0 or mx!=row['maximum']:continue
  if row['kind']=='heal':cur+=min(mx-cur,received_heal(owner,e,c,(cur,mx),row['amount']))
  elif c['now']<row['shield_until']:shields[row['key']]=dict(capacity=row['amount'],until=row['shield_until'],scope=tuple(c['scope']),source=row['root'])
  seen[row['key']]=dict(at=c['now'],source_lease=row['source_lease']);used.append(row)
 while len(seen)>512:seen.pop(next(iter(seen)))
 c['wanxiang_team_delivery_sources']=tuple(used)
 c['wanxiang_current_mark']=mark
 return out,({0:(cur,mx)}if cur!=hp[0]else{})

def due(owner,e,now):
 team=getattr(owner.c,'team',None)
 if type(team)is not RaidTeam or team.detached:return False
 sample=owner._sample()
 if not sample:return False
 pos=tuple(sample[0])if getattr(owner,'context',None)else(*sample['physical_position'],sample['position'][3])
 c=dict(scope=_scope(owner,e),position=pos,now=now);seen=(e.state or{}).get('status',{}).get(ACK,{})
 if any(r['key']not in seen for r in deliveries(owner,e,c)):return True
 if enabled(e):
  low={p['scope'][0]for p in peers(owner,e,c['scope'],pos)if p['hp'][0]*2<p['hp'][1]}
  hp=owner.store.state.powers[0]
  if 0<hp[0]*2<hp[1]:low.add(e.actor)
  return any(tag.startswith('ranqing:')and row['enhanced']and row['target']in low and now<row['until']for tag,row in(e.state or{}).get('career_semantics',{}).get('13',{}).get('statuses',{}).items())
 return False

def validate_tick(owner,e,c,actual):
 used=c.get('wanxiang_team_delivery_sources',())
 if used and any(row not in deliveries(owner,e,actual)for row in used):raise ValueError('万象治疗/盾来源在接收者Store前改变')
 if 'wanxiang_current_mark'in c and _winner(owner,e,actual,e.state or{})!=c['wanxiang_current_mark']:raise ValueError('沁染唯一印记在接收者Store前改变')

def validate_proposal(p):
 e=p.controller
 if not enabled(e):return
 for a in p.applied:
  if a['kind']=='require_party_mark_claim':
   claim=_winner(p.owner,e,dict(scope=p.scope,now=e.clock()),e.state or{})
   if claim is None or any(claim[k]!=v for k,v in a['claim'].items()):raise ValueError('沁染小队唯一印记在源方Store前改变')
 old=(p.before_state or{}).get('status',{}).get(KEY,{})
 added=[r for key,r in p.state.get('status',{}).get(KEY,{}).items()if key not in old]
 if not added:return
 current=peers(p.owner,e,p.scope,p.position)
 for r in added:
  if not any(q['lease_token']==r['target_lease']and tuple(q['scope'])==tuple(r['target_scope'])and q['generation']==r['target_generation']and tuple(q['hp'])==tuple(r['expected_hp'])for q in current):
   raise ValueError('万象真实治疗对象在源方Store前改变')

def absorb(e,state,c,remaining):
 out=copy.deepcopy(state);shields=out.get('status',{}).get(SHIELDS,{})
 for key,row in sorted(shields.items(),key=lambda p:p[1]['until']):
  if c['now']>=row['until']or tuple(row['scope'])!=tuple(c['scope']):del shields[key];continue
  take=min(remaining,row['capacity']);remaining-=take
  if take==row['capacity']:del shields[key]
  else:row['capacity']-=take
 return out,remaining

def received_heal(owner,e,c,hp,amount):
 if hp[0]*2<hp[1]:
  from native_career_event_read import values
  state,_,_=values(e,c)
  mark=_winner(owner,e,c,state or{})
  if mark and mark['enhanced']and e.actor in(mark['source_actor'],mark['target']):
   c['wanxiang_current_mark']=mark;amount=math.floor(amount*1.3)
 from native_dungeon_healing import received
 return received(owner,amount)
