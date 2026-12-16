"""Offline first-appearance scheduling using original native presentation.

The socket owner thread schedules packets; the scoped frame bridge owns cameras.
No original server trigger, child ordering or missing cutscene is invented as fact.
"""
from pathlib import Path
import json,math
from native_dungeon_intro_lifecycle import Scope,IntroLifecycle
from native_dungeon_presentations import plan,CLOSE_SPAWN_CAMERA
from native_birth_visuals import build_step
from intro_protocol import build_generic_event,build_camera_stop

POLICY='offline-born-and-scoped-camera-v1'

def enabled(root):
    path=Path(root)/'offline_dungeon_rules.json'
    if not path.exists():return False
    from native_dungeon_runtime import expanded_enabled
    data=json.loads(path.read_text(encoding='utf8')).get('boss_appearances',{})
    return expanded_enabled(root) and data.get('enabled') is True and data.get('policy')==POLICY

def close_spawn_camera_requested(root):
    path=Path(root)/'offline_dungeon_rules.json'
    if not path.exists():return False
    data=json.loads(path.read_text(encoding='utf8')).get('boss_appearances',{})
    return data.get('enabled')is True and data.get('policy')==POLICY and data.get('close_spawn_camera')==CLOSE_SPAWN_CAMERA

class BossIntroductions:
    def __init__(self,runtime,terrain,emit,*,planner=None):
        self.r=runtime;self.bridge=terrain.enable_intros();self.emit=emit
        # Explicit test/custom planners remain authoritative. Production reads
        # only the rules beside this role's existing PurchaseStore.
        if planner is None:
            adapted=close_spawn_camera_requested(runtime.store.path.parent)
            self.planner=lambda mid,bid:plan(mid,bid,close_spawn_camera=adapted)
        else:self.planner=planner
        self.life=IntroLifecycle(max_duration=32,start_timeout=2)
        self.cue=None;self.seen=set();self.release_at=0;self.visual_flow=0;self.outbox=[]

    def _key(self,row):return (self.r.mall.actor,self.r.context['id'],self.r.context['map_id'],row['boss_id'])
    def spawn_identity(self,row):
        if 'heart_sword'in self.r.context or self.r.context['map_id']==10127:return row['boss_id']
        return self.planner(self.r.context['map_id'],row['boss_id'])['target_id']
    def spawned(self,row,actor):
        if 'heart_sword'in self.r.context or self.r.context['map_id']==10127:
            self.cue=None;return
        self.cue=dict(row=row,actor=actor,plan=self.planner(self.r.context['map_id'],row['boss_id']),
            key=self._key(row),spawned=self.r.clock(),pending=self._key(row) not in self.seen,
            token=None,scope=None,started=None,prepared=False,next_step=0,camera_done=False)

    def _actions(self,actions):
        packets=[]
        for action in actions:
            if action.kind!='stop':continue
            owns_camera=bool(self.cue and self.cue.get('token')==action.token and
                (self.cue.get('prepared') or self.cue.get('started') is not None))
            self.bridge.stop(action)
            if owns_camera and action.cleanup_allowed and self.bridge.matches_scope(action.scope):packets.append(build_camera_stop(-1))
            if self.cue and self.cue.get('token')==action.token:
                self.cue['pending']=False;self.cue['token']=None;self.cue['next_step']=len(self.cue['plan']['born_steps'])
            self.release_at=self.r.clock()+.6
            self.emit('dungeon_intro_finished',boss_id=action.boss_id,instance=action.scope.instance,
                reason=action.reason,cleanup_allowed=action.cleanup_allowed)
        return packets

    def cancel(self,reason):
        packets=self._actions(self.life.cancel(reason,now=self.r.clock()))
        if self.cue:self.cue['pending']=False
        self.bridge.revoke();return packets

    def reset_scene(self):
        self.life.context(None,ready=False,alive=False,now=self.r.clock())
        self.bridge.revoke();self.cue=None;self.release_at=0;self.outbox=[]

    def handle_skip(self,inner):
        active=self.life.active;c=self.cue
        if not active or not c or c['token']!=active['token'] or c['plan']['logic_id'] is None:return None
        from native_dungeon_intro_feedback import decode_camera_skip
        try:decode_camera_skip(inner,self.r.mall.actor,c['plan']['logic_id'])
        except ValueError:return None
        if not self.r.active() or not self.bridge.matches_scope(active['scope']):return []
        return self._actions(self.life.finish(active['token'],active['scope'],reason='skipped',now=self.r.clock()))

    def blocked(self,boss_id):
        c=self.cue
        if not c or c['row']['boss_id']!=boss_id:return False
        if self.life.ai_blocked(boss_id) or self.r.clock()<self.release_at:return True
        if c['pending']:
            sample=self.r._sample();b=self.r.boss
            return bool(sample and b and math.dist(sample[0][:3],b['physical'][:3])<=3500)
        return False

    def poll(self):
        r=self.r;now=r.clock();packets=[];ctx=r.context
        scope=Scope(r.mall.actor,ctx['id'],ctx['map_id'],r.c.npcs.scene) if r.active() else None
        sample=r._sample() if scope else None
        ready=sample is not None;alive=r.store.state.powers[0][0]>0
        packets.extend(self._actions(self.life.context(scope,ready=ready,alive=alive,now=now)))
        if not scope or not ready or not alive:
            self.bridge.revoke();return packets
        if not self.bridge.heartbeat(scope):
            active=self.life.active
            if active:packets.extend(self._actions(self.life.finish(active['token'],scope,reason='playback_failed',now=now)))
            self.bridge.revoke();return packets
        c=self.cue;b=r.boss
        if not c or not b or b['actor']!=c['actor'] or b['hp'][0]<=0:return packets
        if c['pending'] and now-c['spawned']>=.3 and math.dist(sample[0][:3],b['physical'][:3])<=3500:
            p=c['plan'];actions=self.life.boss_spawned(c['row']['boss_id'],p['cue_id'],
                duration=min(32,p['hold_duration']+2),now=now)
            if actions:
                action=actions[0];c.update(pending=False,token=action.token,scope=scope)
                self.seen.add(c['key'])
                if len(self.seen)>1024:self.seen={c['key']}
                ok=self.bridge.start(action,npc_actor=c['actor'],target_id=p['target_id'],
                    duration_ms=min(15000,math.ceil((p['camera_duration']+2)*1000)),mode=p['mode'])
                if not ok:packets.extend(self._actions(self.life.acknowledge(action.token,scope,started=False,now=now)))
                self.emit('dungeon_intro_offered',instance=ctx['id'],map_id=ctx['map_id'],boss_id=c['row']['boss_id'],
                    mode=p['mode'],target_id=p['target_id'],born_steps=len(p['born_steps']),policy=POLICY)
        for event in self.bridge.take_events():
            if c['token'] is None or event['token']!=c['token'] or c['scope']!=scope:continue
            token=c['token'];status=event['status']
            if status=='prepared' and not c['prepared'] and c['plan']['mode']=='original':
                if self.life.permits(token,scope,now=now):
                    p=c['plan'];packets.append(build_generic_event(0,p['logic_id'],p['function_id'],(c['actor'],0,0,0)))
                    c['prepared']=True
                    self.emit('dungeon_intro_original_dispatched',instance=ctx['id'],boss_id=c['row']['boss_id'],function_id=p['function_id'])
            elif status=='started':
                if self.life.permits(token,scope,now=now):
                    self.life.acknowledge(token,scope,started=True,now=now)
                    if c['started'] is None:c['started']=now
                    self.emit('dungeon_intro_started',instance=ctx['id'],boss_id=c['row']['boss_id'],mode=c['plan']['mode'])
            elif status=='failed':
                packets.extend(self._actions(self.life.finish(token,scope,reason='playback_failed',now=now)))
            elif status=='stopped':
                if 'duration_timeout' in event.get('reason',''):c['camera_done']=True
                else:packets.extend(self._actions(self.life.finish(token,scope,
                    reason='skipped' if 'skip' in event.get('reason','').lower() else 'playback_failed',now=now)))
        if c['token'] is not None and c['started'] is not None:
            elapsed=now-c['started'];steps=c['plan']['born_steps']
            while c['next_step']<len(steps) and elapsed>=steps[c['next_step']]['at']:
                step=steps[c['next_step']];self.visual_flow=(self.visual_flow+1)&65535
                packets.append(build_step(c['actor'],step['root_skill'],step['index'],request_flow=self.visual_flow,direction=b['row']['position'].get('heading')))
                c['next_step']+=1
                self.emit('dungeon_intro_birth_visual',instance=ctx['id'],boss_id=c['row']['boss_id'],
                    root_skill=step['root_skill'],index=step['index'],offset=step['at'])
            if elapsed>=c['plan']['hold_duration']:
                packets.extend(self._actions(self.life.finish(c['token'],scope,now=now)))
        return packets
