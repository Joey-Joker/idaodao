"""地面观测在其原动作时刻完成落地和轻功就绪状态安装。"""
from dataclasses import dataclass
import copy
import hashlib
import math
import pickle
from weakref import WeakValueDictionary

_SEAL=object()
_STOPPED=WeakValueDictionary()


@dataclass(frozen=True,eq=False)
class Stopped:
    seal:object
    producer:object
    action:object
    state:dict
    lifecycle:dict
    headers:tuple
    signature:str

    def digest(self):
        return hashlib.sha256(pickle.dumps((id(self.producer),id(self.action),
            self.state,self.lifecycle,self.headers),protocol=5)).hexdigest()

    def validate(self,action):
        from native_career_lifecycle import runtime_stamp
        if(self.seal is not _SEAL or _STOPPED.get(id(self))is not self
           or self.action is not action or self.producer is not action.owner.c.skill_facts
           or self.signature!=self.digest()or action.entry.state!=self.state
           or runtime_stamp(action.entry)!=self.lifecycle):
            raise ValueError('移动停止完成凭据或职业状态改变')
        action.boundary.validate_request(action.owner.c,0xc,action.boundary.inner)
        expected=copy.copy(action.before)
        expected.before_state=self.state;expected.headers=self.headers
        expected.validate()
        return self


def complete_stop(producer,action,quote,cancelled):
    from native_career_lifecycle import runtime_stamp
    from native_career_event_read import _headers
    from native_entry_action_phase import _updated_stamp
    expected=copy.deepcopy(action.before.lifecycle_stamp)
    if cancelled:
        old=expected['entry'];issued=old[4];rows={}
        for key,row in issued[2]:
            if dict(row[2])[('str','valid')][1]:
                row=_updated_stamp(row,cancel_reason='owned_movement_stop')
            rows[key]=_updated_stamp(row,valid=False)
        expected['entry']=(old[0],old[1]+1,old[2]+1,('NoneType',None),
            issued[:2]+(tuple(rows.items()),))
    if (runtime_stamp(action.entry)!=expected or action.entry.state!=quote['state']
        or quote['expected_version']!=action.before.before_state['version']):
        raise ValueError('原移动停止夹带了其他职业变化')
    headers=_headers(action.owner,action.entry)
    headers=(action.before.headers[0],headers[1],headers[2])
    receipt=Stopped(_SEAL,producer,action,copy.deepcopy(quote['state']),expected,headers,'')
    object.__setattr__(receipt,'signature',receipt.digest())
    _STOPPED[id(receipt)]=receipt
    action.record_movement_stop(receipt)


@dataclass(frozen=True)
class Applied:
    seal:object
    producer:object
    action:object
    before:tuple
    after:tuple
    signature:str

    def digest(self):
        return hashlib.sha256(pickle.dumps((id(self.producer),id(self.action),
            self.action.observation.signature,self.before,self.after),protocol=5)).hexdigest()

    def validate(self,action):
        from native_skill_facts import SkillFacts
        e=action.entry
        if(self.seal is not _SEAL or self.action is not action
           or type(self.producer)is not SkillFacts or self.producer is not action.owner.c.skill_facts
           or self.producer._applied_action is not self or self.signature!=self.digest()
           or self.before!=(action.before.before_state,action.before.lifetime[0],action.before.lifetime[2])
           or self.after!=(e.state,e.scope,e.serial)
           or action.owner.store.state is not action.before.before_store):
            raise ValueError('地面状态安装必须来自同一原动作和事实控制器')
        action.observation.validate(action.owner,action.boundary)
        return self


def apply(producer,action):
    from native_career_action_read import ActionRead
    from native_skill_facts import SkillFacts
    if(type(action)is not ActionRead or type(producer)is not SkillFacts
       or action.owner.c.skill_facts is not producer):
        raise ValueError('地面状态应用要求原动作和事实控制器')
    action.validate()
    if action.observation is None:raise ValueError('地面状态应用缺少动作时捕获的原生观测')
    facts=action.observation.facts()
    if not facts['available']:return []
    point=facts['observed_position'];values=facts['values']
    grounded=(values.get('native_grounded')is True and point[3]==action.position[3]
              and math.dist(point[:3],action.position[:3])<=40)
    e=action.entry;before=(copy.deepcopy(e.state),e.scope,e.serial)
    packets=producer._apply(action.scope,action.at,grounded,values.get('original_native_is_air'))
    after=(copy.deepcopy(e.state),e.scope,e.serial)
    if after!=before:
        receipt=Applied(_SEAL,producer,action,before,after,'')
        object.__setattr__(receipt,'signature',receipt.digest())
        producer._applied_action=receipt
        action.record_facts(receipt)
    return packets
