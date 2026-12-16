"""Narrow normal-Skills provenance for Zhenwu's original driver children.

No packets,damage,resource edits or Store operations are performed here.
18102201 is owner movement with zero original damage;only18101501's delayed
DEFAULT is an impact. The existing600ms controller is unchanged. Two seconds
after its due time is an explicit offline stale-tail watchdog,not native AI.
"""
import math,struct
from native_career_action_read import now as action_now
from native_dungeon_packets import _cast_layout
from native_zhenwu_window import DRIVER_POSTPONE_MS,WINDOW_MS
from native_zhenwu_shadow import shadow_actor_id

SOURCE_BEFORE_SHA256='9f3298350da17255853358dc7fd0396d07fed610dbf3995346289871c3fbf5be'

ROOT=18102001;BASIC=18101001;IMPACT=18101501;OWNER_MOVE=18102201

def signature(packet):
    if type(packet)is not bytes or len(packet)<46 or int.from_bytes(packet[4:8],'big')!=0x15F:return None
    try:_,count_at,_,_=_cast_layout(packet)
    except ValueError:return None
    flow,routine=struct.unpack_from('>HH',packet,count_at-4)
    return int.from_bytes(packet[12:16],'big'),int.from_bytes(packet[16:24],'big'),flow,routine

def admission(r,request):
    if request['spell_id']!=ROOT or r.c.profile.get('id')!=0:return None
    s=r.c.active[0];w=getattr(s,'zhenwu_window',None);now=action_now(r)
    if (w is None or w.actor!=r.mall.actor or getattr(s,'actor',None)!=r.mall.actor or
        ROOT not in r.c.profile.get('skills',()) or not w.marker_active or not w.permits(ROOT,at=now)):return None
    recent=[k for k,v in r.casts.items() if k[0]==BASIC and v.get('accepted') and
        v.get('instance')==r.instance and v.get('scene')==r.scene and
        0<=now-v['created']<=WINDOW_MS/1000 and s.seen.get(k)]
    if not recent:return None
    return dict(skills_id=id(s),window_id=id(w),window_until=w.until,basic_key=recent[-1],
        instance=r.instance,scene=r.scene,actor=r.mall.actor)

def arm(r,key,cast,packet):
    a=cast.get('driver_admission');s=r.c.active[0];w=getattr(s,'zhenwu_window',None)
    if (not a or w is None or id(s)!=a['skills_id'] or id(w)!=a['window_id'] or
        r.c.profile.get('id')!=0 or w.actor!=a['actor'] or r.mall.actor!=a['actor'] or
        r.instance!=a['instance'] or r.scene!=a['scene'] or not r.boss or r.boss['hp'][0]<=0):return None
    if signature(packet)!=(ROOT,r.mall.actor,key[1],0x101):return None
    initial=s.seen.get(key,())
    if packet not in initial or not isinstance(w.driver_tail,tuple) or len(w.driver_tail)!=2:return None
    due,tail=w.driver_tail;now=action_now(r)
    if (type(due)not in(int,float) or not math.isfinite(due) or
        due<cast['created']+DRIVER_POSTPONE_MS/1000-1e-6 or due>now+DRIVER_POSTPONE_MS/1000+1e-6 or
        now>due+WINDOW_MS/1000 or w.marker_active or w.until!=0 or w.interrupt_until<=now):return None
    try:
        opens=[p for p in initial if signature(p)==(IMPACT,r.mall.actor,key[1],0x21)]
        moves=[p for p in initial if signature(p)==(OWNER_MOVE,r.mall.actor,key[1],0x101)]
        impacts=[p for p in tail if signature(p)==(IMPACT,r.mall.actor,key[1],0x100)]
    except ValueError:return None
    puppet=shadow_actor_id(r.mall.actor)
    def turn(p):return type(p)is bytes and len(p)>=20 and int.from_bytes(p[4:8],'big')==0xB and int.from_bytes(p[12:20],'big')==puppet
    if len(opens)!=1 or len(moves)!=1 or len(impacts)!=1 or not any(turn(p)for p in initial)or not any(turn(p)for p in tail):return None
    rows={row['id']:row for row in r.c.profile['resources']['rows']}
    if any(sid not in rows for sid in (ROOT,IMPACT,OWNER_MOVE)):return None
    if any(any(rows[sid]['words'][24:29])for sid in (ROOT,OWNER_MOVE)):return None
    if (rows[IMPACT]['selection'].get('cooperatorType')!=1 or rows[IMPACT]['selection'].get('range')!=400 or
        rows[IMPACT]['selection'].get('refPoint')!=1 or IMPACT not in r.c.profile.get('script_casts',())):return None
    return dict(skills_id=id(s),window_id=id(w),actor=r.mall.actor,instance=r.instance,scene=r.scene,
        boss=r.boss['actor'],due=due,expires=due+WINDOW_MS/1000,source_tail=w.driver_tail,
        initial_open=opens[0],initial_move=moves[0],impact=impacts[0],status='armed')

def impact_reason(r,driver,packet):
    s=r.c.active[0];w=getattr(s,'zhenwu_window',None);b=r.boss;now=action_now(r)
    if (driver.get('status')!='armed' or not r.active() or r.store.state.powers[0][0]<=0 or
        not b or b['hp'][0]<=0 or r.c.profile.get('id')!=0 or id(s)!=driver['skills_id'] or
        w is None or id(w)!=driver['window_id'] or s.actor!=driver['actor'] or w.actor!=driver['actor'] or
        r.mall.actor!=driver['actor'] or r.instance!=driver['instance'] or r.scene!=driver['scene'] or
        b['actor']!=driver['boss'] or (r.intros and r.intros.blocked(b['row']['boss_id']))):return 'driver_scope_or_cancelled'
    if packet!=driver['impact']:return 'driver_packet_not_from_owned_tail'
    if now<driver['due']:return 'driver_before_default'
    if now>driver['expires']:return 'driver_tail_expired'
    # The actual normal Window.poll consumed the queued source before passing
    # its bytes to Runtime. A caller cannot pass an early/copied DEFAULT while
    # the genuine source is still pending and claim it came from the scheduler.
    if w.driver_tail is driver['source_tail']:return 'driver_tail_not_polled'
    if w.driver_tail is not None:return 'driver_tail_replaced'
    return None

def cancel(r,cast):
    d=cast.get('driver')
    if not d or d.get('status')!='armed':return False
    active=getattr(r.c,'active',())or();s=active[0]if active else None;w=getattr(s,'zhenwu_window',None)
    if id(s)==d['skills_id'] and w is not None and id(w)==d['window_id'] and w.driver_tail is d['source_tail']:w.driver_tail=None
    d['status']='cancelled';cast['hit']=True;return True
