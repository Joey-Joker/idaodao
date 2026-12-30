"""14门派代表入口的真实双Coordinator冒烟；临时角色、原怪物、合成地形。"""
from pathlib import Path
import argparse,collections,copy,hashlib,json,random,shutil,struct,sys,time,traceback,unittest

CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static')]
from static.skill_semantics import test_player_combat_session as session
from native_player_combat_service import Service
from static.world_mobs.native_world_mob_catalog import catalog
from native_growth_profile import compose_profile

OUT=Path(__file__).with_name('career_coordinator_smoke_20261116')
SPECS={
 0:((18110001,'上善',False),(18108001,'和光同尘',True)),
 1:((16102001,'无痕剑意',False),(16108001,'回风落雁',True)),
 2:((15310001,'无敌无我',False),(15308001,'贯甲箭',True)),
 3:((13112001,'江湖醉',False),(13118001,'奔雷拳',True)),
 4:((14109001,'形神合',False),(14119001,'乳燕归巢',True)),
 5:((17111001,'百鬼潜行',False),(17100001,'十字望月',True)),
 6:((11010000,'如是我闻',False),(11001001,'三昧般若',True)),
 7:((12109001,'伞舞盾',False),(12112001,'寒林疏芳',True)),
 8:((19191001,'格挡',False),(19107001,'浪子三唱',True)),
 9:((20009001,'天地醉心',False),(20003001,'大音希声',True)),
10:((11131001,'嘲风岳',False),(11112000,'麒麟战破',True)),
11:((11141032,'雪衣格挡',False),(11141018,'雪衣普攻',True)),
12:((11151301,'长生格挡',False),(11150001,'长生普攻',True)),
13:((11160801,'遁锋藏',False),(11160001,'点霜毫',True)),
}


class Connection(session.ConnectionOwner):
 def _create(self):
  t=self.test;self.commands=[];self.answers=0;self.counts=collections.Counter()
  self.terrain=session.TerrainBridge(clock=lambda:t.now);self.terrain.bind(self.commands.append)
  self.c=session.create_career_handlers(session.fixture.CANDIDATE,lambda event,**data:self.events.append((event,data)),
   terrain=self.terrain,team_registry=t.registry,youyu_casts=t.casts,player_combat=t.service)[0]
  self.replay=session.ReplaySession(session.fixture.CANDIDATE,[self.c],connection=self.server)
  t.f.login(self.c);t.f.select(self.c,self.role)
  for obj in(self.c.active[0],self.c.active[0].entry_skills,self.c.active[1].bag.effect_handler,
             self.c.world_mobs,self.c.skill_facts,self.c.mana_restore):obj.clock=lambda:t.now
  self.c.world_mobs.rng=random.Random(0)
  # 正式资料重组/刷新；没有热改description标志、职业资源或目标事实。
  refreshed=compose_profile(self.c.base_profile,self.c.active[2].store.state)
  self.refresh_packets=self.c.sync_shenbing_profile(refreshed)
  self.c.handle_request(0xd47,self.raw(0xd47,struct.pack('>III',self.c.travel.location['map_id'],0,0)))
  self.e=self.c.active[0].entry_skills;self.store=self.c.active[2].store;self.effect=self.c.active[1].bag.effect_handler
  self.sample()
 def sample(self):
  self.sequence+=1;c=self.c;t=self.test
  payload=dict(kind='npc_player_sample',scene=c.npcs.scene,actor=str(self.role['actor_id']),map_id=c.npcs.map_id,
   position=[self.x,t.y,1500,0],physical_position=[self.x,t.y,3000],z_factor=2,placement_sequence=self.sequence,
   native_status=dict(water=dict(known=True,value=False,status_enum=24,reason='synthetic smoke terrain',nodes=0,bytes=10),
    battle=dict(known=True,value=False,actor_state=0,reason='synthetic smoke terrain',bytes=298)),
   native_facing=dict(policy=session.FACING,known=True,getter=0x1a91640,component_getter=0x182d6f0,
    direction_mode=0,vector=[0.,1.],physical_vector=[1.,0.],unit=[0.,1.]))
  if self.terrain.player_history is not None:
   payload.update(history_nonce=self.terrain.history_nonce,source_sequence=self.sequence)
  if not self.terrain.receive(payload):raise AssertionError('actual TerrainBridge refused synthetic sample')
 def ground(self):
  commands=self.commands[:];self.commands.clear()
  for command in commands:
   if command.get('type')!='npc_height_query':continue
   q=command['payload'];answer=dict(q,kind='npc_height_result',points=[dict(p,ok=True,wire_z=1500,physical_z=3000,z_factor=2)for p in q['points']])
   if not self.terrain.receive(answer):raise AssertionError('actual issued terrain answer rejected')
   self.answers+=1
 def observe(self):
  self.counters=[]
  for obj,name,label in((self.c,'handle_request','handle_request'),(self.c,'accepted_combat','accepted_combat'),
                       (self.c.team,'refresh_effects','team_refresh'),(self.c.fashion_youyu,'publish_current','youyu_publish')):
   original=getattr(obj,name)
   def wrapper(*a,_original=original,_label=label,**kw):
    self.counts[_label]+=1
    return _original(*a,**kw)
   setattr(obj,name,wrapper);self.counters.append((obj,name,original))
 def pending(self):
  return dict(entry=bool(self.e.pending),skills=bool(self.c.active[0].pending),world_landings=bool(self.c.world_mobs.landings))


class Case(unittest.TestCase):
 def ready(self,career):
  self.f=session.fixture.CareerSessionTests();self.f.setUp();self.addCleanup(self.f.tearDown)
  shutil.copyfile(CORE/'offline_world_mob_rules.json',self.f.root/'offline_world_mob_rules.json')
  point=next(p for p in catalog().map(10011)['points']if p['point_id']==888)
  self.y=point['y'];self.x=point['x']-100
  base=self.f.session.roles.roles[0]
  roles=[dict(base,actor_id=base['actor_id']+800+career*2+i,career=career,level=130,map_id=10011,
    map_x=self.x+i*20,map_y=self.y,name='门派入口冒烟'+str(career)+'-'+str(i))for i in(0,1)]
  session.save_roles(self.f.root/'offline_roles.json',roles)
  self.now=time.monotonic();self.registry=session.Registry(clock=lambda:self.now)
  self.peers=session.Peers(self.registry);self.casts=session.Casts(self.peers);self.service=Service(self.casts)
  self.a=Connection(self,roles[0],self.x);self.addCleanup(self.a.close)
  self.b=Connection(self,roles[1],self.x+20);self.addCleanup(self.b.close)
  for owner in(self.a,self.b):
   for packet in owner.refresh_packets:owner.send(packet)
  self.packets=[]
  for _ in range(4):self.flush()
  for owner in(self.a,self.b):owner.call(owner.observe)
  self.target=self.a.call(lambda:next(a for a,m in self.a.c.world_mobs.state['mobs'].items()if m['point_id']=='888'))
 def flush(self):
  for owner in(self.a,self.b):
   owner.call(owner.sample);owner.call(owner.ground);self.packets.extend(owner.pump())
 def one(self,root,name,targeted,flow):
  a=self.b if targeted else self.a
  actor=a.call(lambda:next(rid for rid,m in a.c.world_mobs.state['mobs'].items()if m['point_id']=='888'))if targeted else 0
  start=len(a.events);before=a.state();counts=dict(a.counts)
  row=dict(root=root,name=name,target=actor,flow=flow,description_enabled=a.call(lambda:a.e.profile.get('_description_semantics_enabled')),
   learned=a.call(lambda:root in a.c.profile['skills']),entry_handles=a.call(lambda:a.e.handles(root)),threads=[a.thread.ident,self.b.thread.ident])
  raw=session.skill_request(root,flow,actor,actor=a.role['actor_id'],direction=0.)
  row['input']=raw.hex();t0=time.perf_counter()
  try:
   opening=a.dispatch(raw);row['opening_mids']=[int.from_bytes(p[4:8],'big')for p in opening]
   elapsed=0
   while elapsed<12:
    self.flush();self.now+=.05;elapsed+=.05
    image_ready=True
    if root in(20003001,20013001):
     purpose='dayin'if root==20003001 else'jieyu'
     image=a.call(lambda:copy.deepcopy((a.e.state or{}).get('career_image_owner',{}).get('entities',{}).get(purpose)))
     image_ready=bool(image and image['phase']=='active'and image.get('transport_write',0)>0)
     row['image']=image
     if elapsed>=5 and not image_ready:row['image_wait_exhausted']=True;break
    if elapsed>=.5 and image_ready and not any(a.call(a.pending).values()):
     self.flush();break
   row['poll_seconds']=round(elapsed,3);row['pending']=a.call(a.pending)
   row['accepted']=a.call(lambda:copy.deepcopy(a.e.last_result))
   if a.role['career']==5:row['dedicated_result']=a.call(lambda:copy.deepcopy(a.c.active[0].wudu_advanced.last_result))
   row['cast']=a.call(lambda:copy.deepcopy(a.c.world_mobs.casts.get((root,flow))))
   row['state']='completed'
  except Exception:
   row.update(state='exception',error=traceback.format_exc())
  row['wall_seconds']=time.perf_counter()-t0;row['after']=a.state();row['before']=before
  row['counters']={k:a.counts[k]-counts.get(k,0)for k in a.counts}
  row['events']=[dict(event=k,**v)for k,v in a.events[start:]if 'career'in k or 'hit'in k or 'reject'in k or 'exception'in k or 'failed'in k]
  row['unexecuted']=[dict(event=e['event'],**action)for e in row['events']for action in e.get('unexecuted',())]
  row['lifecycle_failures']=[action for action in row['unexecuted']if action['event']=='career_image_lifecycle_committed']
  if(row['lifecycle_failures']or row.get('image_wait_exhausted'))and row['state']=='completed':row['state']='effect_unexecuted'
  row['terrain_answers']=a.answers;row['peer_published']=self.b.call(lambda:self.b.c.fashion_youyu.tx.lease.token in self.peers.views)
  return row


def hashes():
 paths=set(CORE.glob('native_*.py'))|set(CORE.glob('fashion_youyu*.py'))|{CORE/p for p in ('career_session.py','career_profiles.py','npc_terrain.py','static/skill_semantics/test_player_combat_session.py',Path(__file__).relative_to(CORE).as_posix())}
 return {p.relative_to(CORE).as_posix():hashlib.sha256(p.read_bytes()).hexdigest()for p in sorted(paths)}
def safe(value):
 if isinstance(value,bytes):return dict(bytes=len(value),sha256=hashlib.sha256(value).hexdigest())
 if isinstance(value,dict):return {str(k):safe(v)for k,v in value.items()}
 if isinstance(value,(list,tuple)):return [safe(v)for v in value]
 if isinstance(value,(str,int,float,bool))or value is None:return value
 return repr(value)
def main():
 parser=argparse.ArgumentParser();parser.add_argument('careers',nargs='*',type=int);args=parser.parse_args()
 OUT.mkdir(exist_ok=True);before=hashes();rows=[]
 for career in args.careers or range(14):
  case=Case()
  try:
   case.ready(career)
   for i,(root,name,targeted)in enumerate(SPECS[career]):
    row=case.one(root,name,targeted,500+i);row['career']=career;rows.append(row)
    print(json.dumps({k:row.get(k)for k in('career','root','name','state','accepted','pending','error')},ensure_ascii=False),flush=True)
    if row['state']=='exception':break
  except Exception:
   rows.append(dict(career=career,state='fixture_exception',error=traceback.format_exc()));print(rows[-1],flush=True)
  finally:case.doCleanups()
  (OUT/'partial.json').write_text(json.dumps(safe(rows),ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 after=hashes();changes={k:dict(before=before.get(k),after=after.get(k))for k in set(before)|set(after)if before.get(k)!=after.get(k)}
 report=dict(schema='representative-full-coordinator-smoke-v1',careers=args.careers or list(range(14)),rows=rows,source_before=before,source_after=after,source_changes=changes,source_stable=not changes,
  scope='Formal temporary Roles activation and composed profile refresh; real two-thread Coordinator/ReplaySession/socket delivery; original map10011 point888 target spawned through actual TerrainBridge. Ground and pose samples synthetic, no client. Representative roots only; not all208skills.',real_character_modified=False,production_modified=False)
 path=OUT/('result_'+('-'.join(map(str,args.careers))if args.careers else'all')+'.json')
 path.write_text(json.dumps(safe(report),ensure_ascii=False,indent=2)+'\n',encoding='utf8');print(str(path),flush=True)


if __name__=='__main__':main()
