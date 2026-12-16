"""Scoped main-thread camera jobs over the existing owned Frida message channel.

No socket, process, native invocation, Lua evaluation or character writes.
Native playback and its autonomous watchdog live in boss_intro_camera_bridge.js.
"""
import copy,re,uuid
from native_dungeon_intro_lifecycle import Scope

def _u64(value):return type(value)is str and bool(re.fullmatch('[1-9][0-9]{0,19}',value)) and int(value)<2**64
def _scope(value):
    if not isinstance(value,Scope) or not _u64(str(value.actor)) or not _u64(str(value.instance)):raise ValueError('Exact private introduction scope required')
    if type(value.map_id)is not int or not 0<value.map_id<2**31 or not re.fullmatch('[0-9a-f]{32}',value.scene):raise ValueError('Introduction scene/map identity')
    return dict(actor=str(value.actor),instance=str(value.instance),map_id=value.map_id,scene=value.scene)

class IntroBridge:
    def __init__(self,terrain):
        self.t=terrain;self.context=None;self.pending={};self.events=[];self.last_heartbeat=-1e30

    def _valid_current(self,scope):
        fields=_scope(scope);t=self.t;ui=t.instance_ui_context
        return bool(ui and ui.get('active') is True and all(ui.get(k)==v for k,v in fields.items())
                    and t.context=={k:fields[k] for k in ('actor','map_id','scene')})

    def matches_scope(self,scope):
        with self.t.lock:return self._valid_current(scope)

    def heartbeat(self,scope):
        t=self.t
        with t.context_send_lock:
            with t.lock:
                if not self._valid_current(scope):return False
                fields=_scope(scope);fields.update(active=True,logic_id=t.instance_ui_context['logic_id'])
                now=t.clock()
                sender=t.sender
                if sender is None:return False
                if self.context==fields and now-self.last_heartbeat<.4:return True
                self.context=fields
            if sender is None:return False
            try:sender(dict(type='boss_intro_camera_context',payload=dict(fields)))
            except Exception:return False
            with t.lock:
                if self.context==fields:self.last_heartbeat=now
        return True

    def start(self,action,*,npc_actor,target_id,duration_ms,mode):
        if action.kind!='start' or type(action.token)is not int or not 0<action.token<2**53:raise ValueError('Introduction start token')
        if type(action.boss_id)is not int or not 0<action.boss_id<2**31:raise ValueError('Sequential Boss identity')
        if type(npc_actor)is not int or not _u64(str(npc_actor)):raise ValueError('Native Boss RID')
        if type(target_id)is not int or not 0<target_id<2**31:raise ValueError('Native Designer target ID')
        if type(duration_ms)is not int or not 1<=duration_ms<=15000 or mode not in ('original','fallback','adapted'):raise ValueError('Bounded original camera mode')
        if mode=='adapted' and (action.scope.map_id!=10298 or {1:1099,2:1216,3:1292}.get(action.boss_id)!=target_id):raise ValueError('Adapted camera exact Blood-cloth Boss/target required')
        if not self.heartbeat(action.scope):return False
        t=self.t
        with t.context_send_lock:
            with t.lock:
                if not self._valid_current(action.scope) or t.sender is None:return False
                scope=dict(self.context)
                if mode=='original' and scope['logic_id'] is None:return False
                if mode=='adapted' and scope['logic_id']!=13202:return False
                payload={k:v for k,v in scope.items() if k!='active'}
                payload.update(op='start',token=action.token,boss_id=action.boss_id,target_id=target_id,
                    npc_actor=str(npc_actor),duration_ms=duration_ms,mode=mode)
                self.pending[action.token]=dict(payload,_sent_at=t.clock(),_prepared=False,_started=False);sender=t.sender
                while len(self.pending)>64:self.pending.pop(next(iter(self.pending)))
            try:sender(dict(type='boss_intro_camera_command',payload=payload))
            except Exception:
                with t.lock:self.pending.pop(action.token,None)
                return False
        return True

    def stop(self,action):
        if action.kind!='stop':raise ValueError('Introduction stop action')
        if type(action.token)is not int or not 0<action.token<2**53:return False
        t=self.t
        with t.context_send_lock:
            with t.lock:
                old=self.pending.get(action.token);sender=t.sender
                fields=_scope(action.scope)
                if old is None or any(old.get(k)!=v for k,v in fields.items()):return False
                self.pending.pop(action.token,None)
                if not action.cleanup_allowed or not self._valid_current(action.scope) or sender is None:return False
                payload={k:old[k] for k in ('token','actor','instance','map_id','scene','logic_id')};payload['op']='stop'
            try:sender(dict(type='boss_intro_camera_command',payload=payload))
            except Exception:return False
        return True

    def revoke(self):
        t=self.t
        with t.context_send_lock:
            with t.lock:
                previous=self.context;self.context=None;self.pending.clear();self.events.clear();sender=t.sender
            if previous is not None and sender is not None:
                try:sender(dict(type='boss_intro_camera_context',payload=None))
                except Exception:pass

    def receive(self,payload):
        if type(payload)is not dict or payload.get('kind')!='boss_intro_camera_result':return False
        token=payload.get('token')
        if type(token)is not int:return False
        with self.t.lock:
            original=self.pending.get(token)
            if original is None or any(payload.get(k)!=original[k] for k in ('actor','instance','map_id','scene','logic_id')):return False
            scope=Scope(int(original['actor']),int(original['instance']),original['map_id'],original['scene'])
            if not self._valid_current(scope) or self.t.instance_ui_context['logic_id']!=original['logic_id']:return False
            if type(payload.get('boss_id'))is not int or payload['boss_id']!=original['boss_id']:return False
            if payload.get('op') not in ('start','stop') or payload.get('status') not in ('prepared','started','stopped','failed'):return False
            status,op=payload['status'],payload['op']
            if (status in ('prepared','started') and op!='start') or (status=='stopped' and op!='stop'):return False
            if status in ('prepared','started') and not 0<=self.t.clock()-original['_sent_at']<2:return False
            if type(payload.get('reason',''))is not str or len(payload.get('reason',''))>256:return False
            if status=='prepared':
                if original['mode']!='original' or original['_prepared']:return False
                original['_prepared']=True
            elif status=='started':
                if original['_started'] or (original['mode']=='original' and not original['_prepared']):return False
                original['_started']=True
            self.events.append(copy.deepcopy(payload))
            if len(self.events)>64:del self.events[:-64]
        return True

    def take_events(self):
        with self.t.lock:result=self.events;self.events=[]
        return result
