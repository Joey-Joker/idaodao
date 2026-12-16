"""Scoped native-name requests for server-created living wilderness mobs."""
import copy,re,uuid

def _rid(value,kind):
    return type(value)is str and bool(re.fullmatch('[1-9][0-9]{0,19}',value)) and int(value)<2**64 and (int(value)>>48)&15==kind

class WorldMobNameBridge:
    def __init__(self,terrain):
        self.t=terrain;self.context=None;self.pending={};self.events=[]
    def request(self,scene,owner,map_id,target,template_id,generation):
        fields=self.t._context(scene,owner,map_id);target=str(target)
        if not _rid(fields['actor'],1) or not _rid(target,2):raise ValueError('World name actor kinds')
        if type(template_id)is not int or not 0<template_id<2**31 or type(generation)is not int or not 0<generation<2**31:raise ValueError('World name template/generation')
        token=uuid.uuid4().hex;payload=dict(fields,token=token,target=target,template_id=template_id,generation=generation)
        with self.t.context_send_lock:
            with self.t.lock:
                if self.t.context!=fields or self.t.sender is None:return None
                now=self.t.clock()
                self.pending={k:v for k,v in self.pending.items() if v['_deadline']>now}
                if len(self.pending)>=128:return None
                self.context=dict(fields);sender=self.t.sender
                self.pending[token]=dict(payload,_deadline=now+6)
            try:
                sender(dict(type='world_mob_name_context',payload=dict(fields)))
                sender(dict(type='world_mob_name_command',payload=payload))
            except Exception:
                with self.t.lock:self.pending.pop(token,None)
                return None
        return token
    def revoke(self):
        with self.t.context_send_lock:
            with self.t.lock:
                had_context=self.context is not None;self.context=None;self.pending.clear();self.events.clear();sender=self.t.sender
            if had_context and sender is not None:
                try:sender(dict(type='world_mob_name_context',payload=None))
                except Exception:pass
    def receive(self,value):
        if type(value)is not dict or value.get('kind')!='world_mob_name_result':return False
        with self.t.lock:
            pending=self.pending.get(value.get('token'))
            if pending is None or self.t.context!=self.context or pending['_deadline']<self.t.clock():return False
            if type(value.get('ok'))is not bool:return False
            for key in ('scene','actor','map_id','target','template_id','generation'):
                if type(value.get(key))is not type(pending[key]) or value[key]!=pending[key]:return False
            event={key:copy.deepcopy(value[key]) for key in ('kind','token','scene','actor','map_id','target','template_id','generation','ok')}
            for key in ('reason','before','after','B91','B90','AC'):
                if key in value:event[key]=copy.deepcopy(value[key])
            self.events.append(event);self.events=self.events[-256:];del self.pending[value['token']]
        return True
    def take_events(self):
        with self.t.lock:
            events,self.events=self.events,[]
            for token,pending in list(self.pending.items()):
                if self.t.clock()>=pending['_deadline']:
                    self.pending.pop(token,None)
                    events.append({k:v for k,v in pending.items() if not k.startswith('_')}|dict(kind='world_mob_name_result',ok=False,reason='native_name_initialization_timeout'))
            return events
