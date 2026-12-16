"""Explicit offline source-order XP sequence;not an original server scheduler.

Only learned career3 root13400001 is a request entry. Hidden children are
never granted as arbitrary client cast permissions. All motion is the original
15F resource behavior;no guessed path/position/server teleport is generated.
The authority must commit XP500+MP+root receipt before an ACK/phase is issued.
"""
from collections import OrderedDict
from pathlib import Path
import copy,hashlib,json,math,time
from skill_protocol import build_cast_visual_probe
from skill_support import build_cast_failure
from native_power4 import validated_pair,original_spec

ROOT=13400001;COST=500
CHILDREN=(13400101,13400201,13401001,13401101,13401201,13401301,13401401,13401501,13401601,13401701)
PLAN=Path(__file__).resolve().parent/'static/combat/gaibang_xp_stage_plan.json'
POLICY='offline-gaibang-xp-source-order-animation-guard-v1'
SOURCE_BEFORE_SHA256='3cb9e4ddcf1039fee6eb9ae2ea9191c5e6439771cd357cda141a4ad0378d0a1a'

def load_plan():
    raw=PLAN.read_bytes();data=json.loads(raw)
    if (data.get('schema')!='offline-gaibang-xp-source-order-stage-plan-v1' or data.get('policy')!=POLICY or
        data.get('original_server_scheduler_recovered')is not False or data.get('root_skill')!=ROOT or
        [r['skill_id']for r in data['stages']]!=list(CHILDREN)):raise ValueError('Original Gaibang ten-stage plan identity')
    for ordinal,s in enumerate(data['stages'],1):
        if (type(s['ordinal'])is not int or s['ordinal']!=ordinal or type(s['damage'])is not bool or
            s['damage']!=(s['skill_id']!=13401601) or not 0<float(s['duration_seconds'])<10 or
            s['open_routine']!=(0x21 if ordinal==10 else 0x101) or s['default_routine']!=0x101 or
            s['default_delay_ms']!=(1200 if ordinal==10 else 0)):raise ValueError('Original Gaibang stage/routine timing')
    return data,hashlib.sha256(raw).hexdigest()

class GaibangXP:
    def __init__(self,actor,profile,clock=time.monotonic,emit=lambda *a,**k:None):
        if profile.get('id')!=3 or ROOT not in profile.get('skills',()):raise ValueError('Learned Gaibang XP root required')
        self.actor=actor;self.profile=profile;self.clock=clock;self.emit=emit;self.power_effect=None;self.authority=None
        self.plan,self.plan_sha=load_plan();self.generation=0;self.active=None;self.token=None;self.issued={};self.seen=OrderedDict();self.last_result=None
    def bind_power_effect(self,effect):
        if getattr(effect,'actor_id',None)!=self.actor or not hasattr(effect,'powers'):raise ValueError('Foreign Gaibang XP power handler')
        self.power_effect=effect
    def bind_authority(self,callback):
        if not callable(callback):raise ValueError('Scoped Gaibang XP transaction authority required')
        self.authority=callback
    def cancel(self,reason='cancelled'):
        if self.token and self.token.get('valid'):
            self.token['valid']=False;self.active=None
            self.emit('gaibang_xp_cancelled',actor=self.actor,flow=self.token['flow'],generation=self.generation,reason=reason,policy=POLICY)
    def update_profile(self,profile):
        if profile.get('id')!=3 or ROOT not in profile.get('skills',()):self.cancel('profile_changed')
        self.profile=profile
    def action_read(self):
        from native_career_action_read import active
        owner=getattr(self.authority,'__self__',None)
        action=active(owner)if owner is not None else None
        if action is not None:
            action.validate()
            if action.owner.c.active[0].gaibang_xp is not self or self.actor!=action.entry.actor:
                raise ValueError('Gaibang XP action source changed')
        return action
    def now(self):
        action=self.action_read()
        return action.at if action is not None else self.clock()
    def handle_entry(self,spell,flow,direction,target):
        if spell!=ROOT:return None
        key=(spell,flow)
        if key in self.seen:self.last_result=dict(accepted=False,reason='duplicate_entry',spell=spell,flow=flow);return []
        ack=build_cast_visual_probe(ROOT,self.actor,flow,routine=1,caster_direction=direction)
        try:
            if self.power_effect is None:raise ValueError('xp_unavailable')
            pair=validated_pair(self.power_effect.powers.get(4));maximum,_=original_spec(self.profile)
            if pair[1]!=maximum:raise ValueError('xp_maximum_mismatch')
            if pair[0]<COST:raise ValueError('xp_below_500')
            if self.authority is None:raise ValueError('xp_authority_unavailable')
            # Build every native phase before money/resource/state changes.
            stages=[]
            for raw in self.plan['stages']:
                s=copy.deepcopy(raw);s['open_packet']=build_cast_visual_probe(s['skill_id'],self.actor,flow,routine=s['open_routine'],caster_direction=direction)
                s['default_packet']=(s['open_packet']if s['open_routine']==s['default_routine']else
                    build_cast_visual_probe(s['skill_id'],self.actor,flow,routine=s['default_routine'],caster_direction=direction))
                stages.append(s)
            generation=self.generation+1
            binding,resource_packets=self.authority(dict(spell=ROOT,flow=flow,generation=generation,expected_xp=pair,
                ack=ack,plan_sha=self.plan_sha,policy=POLICY))
            if type(binding)is not dict or type(resource_packets)not in(list,tuple)or any(type(p)is not bytes for p in resource_packets):raise ValueError('Invalid Gaibang XP transaction result')
        except (ValueError,OSError) as error:
            from native_purchase_store import PurchaseError
            if isinstance(error,(OSError,PurchaseError)) and self.action_read() is not None:raise
            self.last_result=dict(accepted=False,reason=str(error)[:240],spell=ROOT,flow=flow,retryable=True,policy=POLICY)
            self.emit('gaibang_xp_rejected',actor=self.actor,**self.last_result)
            return [build_cast_failure(ROOT,flow)]
        self.cancel('new_xp_sequence');self.generation=generation;now=self.now()
        self.token=dict(binding,actor=self.actor,flow=flow,generation=generation,valid=True,created=now)
        self.active=dict(index=0,mode='open',next_at=now,stages=stages,stage_end=None)
        self.issued={ack:dict(kind='root',generation=generation,flow=flow,ordinal=0,skill_id=ROOT,issued_at=now)}
        self.seen[key]=True
        while len(self.seen)>256:self.seen.popitem(last=False)
        self.last_result=dict(accepted=True,spell=ROOT,flow=flow,generation=generation,policy=POLICY,plan_sha=self.plan_sha)
        self.emit('gaibang_xp_started',actor=self.actor,**self.last_result)
        # Root only acknowledges;first stage comes from normal owner polling.
        return [*resource_packets,ack]
    def poll(self):
        if not self.active or not self.token or not self.token['valid']:return []
        now=self.now();a=self.active
        if now<a['next_at']:return []
        if a['index']>=len(a['stages']):self.active=None;self.emit('gaibang_xp_complete',actor=self.actor,flow=self.token['flow'],generation=self.generation);return []
        s=a['stages'][a['index']]
        if a['mode']=='open':
            a['stage_end']=now+s['duration_seconds'];packet=s['open_packet']
            kind='stage_default'if s['default_delay_ms']==0 else'stage_open'
            if s['default_delay_ms']:
                a['mode']='default';a['next_at']=now+s['default_delay_ms']/1000
            else:a['index']+=1;a['next_at']=a['stage_end']
        else:
            # A stalled owner tick must not erase the final DEFAULT hold.
            a['stage_end']=max(a['stage_end'],now+s['duration_seconds']-s['default_delay_ms']/1000)
            packet=s['default_packet'];kind='stage_default';a['mode']='open';a['index']+=1;a['next_at']=a['stage_end']
        self.issued[packet]=dict(kind=kind,generation=self.generation,flow=self.token['flow'],ordinal=s['ordinal'],
            skill_id=s['skill_id'],damage=s['damage'],range_cm=s['range_cm'],issued_at=now,expires=a['stage_end']+2,
            path_requirement_unknown=s['path_requirement_unknown'])
        # No catch-up loop:at most one stage action per actual owner poll.
        return [packet]
    def authorize(self,packet):
        row=self.issued.get(packet)
        if not row or not self.token or not self.token['valid']or row['generation']!=self.generation:return None
        if self.now()>row.get('expires',self.token['created']+30):return None
        return dict(row,scope=dict(self.token))
