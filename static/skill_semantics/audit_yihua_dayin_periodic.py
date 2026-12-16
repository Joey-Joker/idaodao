"""Cold actual paid Dayin/image/native transport/Tick damage observation."""
from pathlib import Path
import copy,hashlib,json,sys
CORE=Path(__file__).resolve().parents[2];sys.path[:0]=[str(CORE),str(CORE/'static/combat')]
from static.skill_semantics import test_career_image_owner as fixture
import native_career_tick_owner as tick
from native_career_image_owner import NS
from native_local_server import LocalServer,ReplaySession,FrameReader,wire
from static.test_career_session_integration import CANDIDATE

FILES=('native_yihua_mechanics.py','native_career_image_owner.py','native_career_image_runtime.py',
 'native_career_image_actions.py','native_career_image_follow.py','native_career_tick_owner.py')
def sources():return{p:hashlib.sha256((CORE/p).read_bytes()).hexdigest()for p in FILES}
def run():
 fixture.ImageOwnerTests.setUpClass();x=fixture.ImageOwnerTests();before=sources();result={}
 try:
  f,e,b,tx,rx,ctx=x.start(coordinated=True);hp=f.r.boss['hp'];start=len(f.events)
  f.route(20003001,1660);result['accepted']=copy.deepcopy(e.last_result)
  result['schedule']=[dict(skill=s['skill'],words24_29=s['row']['words'][24:29])for s in e.pending['plan']['stages']]
  for g in b._jobs.values():f.r.terrain.results[g.ticket]=dict(scene=g.scope[2],points=[dict(**q,ok=True,physical_z=g.origin[2],wire_z=f.f.terrain.wire_z,z_factor=2)for q in g.points])
  p=tick.prepare(e);result['first_tick_image_event']=p.image.event;packets=tick.commit(p)
  packet=next(p for p in packets if b.owns_packet(p));session=ReplaySession(CANDIDATE,[f.c],connection=tx)
  server=LocalServer.__new__(LocalServer);server._send_response(tx,packet,session,FrameReader());result['actual_original_sendall']=rx.recv(8192)==wire(packet)
  f.clock.advance(.26);p=tick.prepare(e)
  if p is None:f.clock.advance(.75);p=tick.prepare(e)
  result['ack_event']=p.image.event;tick.commit(p);image=b.augment(ctx)['image'];result['active_image']=copy.deepcopy(image)
  for _ in range(24):
   f.r.accepted(f.skills.poll_replies())
   for q in f.f.terrain.calls:
    if q['id']not in f.f.terrain.results:f.f.terrain.results[q['id']]=dict(scene=q['scene'],points=[dict(**v,ok=True,physical_z=f.f.terrain.point[2],wire_z=f.f.terrain.wire_z,z_factor=2)for v in q['points']])
   f.clock.advance(.25)
  result['hp_before']=hp;result['hp_after']=f.r.boss['hp']
  result['primary_hits']=[v for k,v in f.events[start:]if k=='dungeon_player_hit'and v['spell']==20003001]
  result['ticks']=[dict(at=v.get('at'),quotes=v.get('quotes'),unexecuted=v.get('unexecuted'))for k,v in f.events[start:]if k=='career_description_tick_committed']
  result['rejections']=[dict(event=k,reason=v.get('reason'))for k,v in f.events[start:]if'reject'in k or'exception'in k]
  result['final_image_state']=copy.deepcopy((e.state or{}).get(NS,{}).get('entities'))
 finally:x.doCleanups()
 after=sources();result.update(schema='actual-dayin-periodic-cold-audit-v1',client_started=False,source_before=before,source_after=after,source_unstable=before!=after,final_freeze=False)
 return result
if __name__=='__main__':
 r=run();p=CORE/'static/skill_semantics/yihua_dayin_periodic_runtime_audit.json';p.write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 print(json.dumps({k:r[k]for k in('accepted','schedule','actual_original_sendall','ack_event','hp_before','hp_after','primary_hits','ticks','rejections','source_unstable')},ensure_ascii=False))
