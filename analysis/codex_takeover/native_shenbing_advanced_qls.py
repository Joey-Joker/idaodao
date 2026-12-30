"""Pure pre-Store QLS rebirth quotes; all quantitative rules are local policy.

Original source proves ownership15, enabled flag and resurrection at8, but not
the missing server's restoration fractions, ICD or God-King duration. No policy
is enabled by default. Parent chooses an explicit policy after its user decision.
No Buff IDs, client calls, writes or independent persistence are fabricated.
"""
from dataclasses import dataclass
from pathlib import Path
import copy,json,math,time
from shenbing_state import validate_progress

class QlsRejected(ValueError):pass

@dataclass(frozen=True)
class QlsTier:
    level:int
    hp_numerator:int
    hp_denominator:int
    mp_numerator:int=0
    mp_denominator:int=1
    invulnerability_seconds:float=0

@dataclass(frozen=True)
class QlsPolicy:
    name:str
    cooldown_seconds:float
    tiers:tuple
    def __post_init__(self):
        if not isinstance(self.name,str)or not self.name.startswith('offline-')or len(self.name)>100:raise QlsRejected('explicit_local_qls_policy_required')
        if type(self.cooldown_seconds)not in(int,float)or not math.isfinite(self.cooldown_seconds)or not 0<self.cooldown_seconds<=86400:raise QlsRejected('qls_policy_cooldown')
        if type(self.tiers)is not tuple or not self.tiers or any(type(t)is not QlsTier for t in self.tiers):raise QlsRejected('qls_policy_tiers')
        if [t.level for t in self.tiers]!=sorted({t.level for t in self.tiers})or self.tiers[0].level!=8:raise QlsRejected('qls_policy_level_gate')
        for t in self.tiers:
            if type(t.level)is not int or not 8<=t.level<=32:raise QlsRejected('qls_policy_level_gate')
            for n,d in((t.hp_numerator,t.hp_denominator),(t.mp_numerator,t.mp_denominator)):
                if type(n)is not int or type(d)is not int or not 0<=n<=d<=10000 or not d:raise QlsRejected('qls_policy_fraction')
            if not t.hp_numerator:raise QlsRejected('qls_policy_positive_rebirth_hp')
            if type(t.invulnerability_seconds)not in(int,float)or not math.isfinite(t.invulnerability_seconds)or not 0<=t.invulnerability_seconds<=30:raise QlsRejected('qls_policy_invulnerability')

# Proposed only. Passing this object is explicit activation by the caller.
PROPOSED_LOCAL_POLICY=QlsPolicy('offline-qls-rebirth-v1',300.,(
    QlsTier(8,1,4,invulnerability_seconds=3.),
    QlsTier(12,1,2,invulnerability_seconds=4.),
    QlsTier(16,1,1,1,4,5.)))

def load_qls_policy(path=None):
    """Explicit editable startup policy,not a hot-reloaded official resource."""
    path=Path(path)if path else Path(__file__).resolve().parent/'static/shenbing/advanced_effect_policy.json'
    data=json.loads(path.read_text(encoding='utf8'))
    if data.get('schema')!='offline-shenbing-combat-policy-v1'or data.get('version')!=1:raise QlsRejected('qls_policy_file')
    qls=data['qls']
    if type(qls.get('enabled'))is not bool:raise QlsRejected('qls_policy_enabled')
    if not qls['enabled']:return None
    if qls.get('god_king_effect')!='invulnerable':raise QlsRejected('qls_policy_effect')
    tiers=tuple(QlsTier(**row)for row in qls['tiers'])
    return QlsPolicy(qls['policy'],qls['cooldown_seconds'],tiers)

def _pool(pair,*,positive=True):
    if not isinstance(pair,(tuple,list))or len(pair)!=2 or any(type(v)is not int for v in pair):raise QlsRejected('qls_power_pair')
    c,m=pair
    if not 0<=c<=m<2**31 or positive and m<1:raise QlsRejected('qls_power_pair')
    return c,m

def _scope(scope,actor):
    if not isinstance(scope,(tuple,list))or len(scope)!=4 or scope[0]!=actor:raise QlsRejected('qls_scope')
    if type(scope[1])is not int or scope[1]<1 or not isinstance(scope[2],str)or not 0<len(scope[2])<=128 or type(scope[3])is not int or scope[3]<0:raise QlsRejected('qls_scope')
    return tuple(scope)

@dataclass(frozen=True)
class QlsRuntime:
    version:int=0
    ready_at:float=0
    invulnerable_until:float=0
    scope:tuple|None=None
    events:tuple=()

def runtime_to_dict(runtime,actor,policy):
    return dict(actor=actor,policy=policy,version=runtime.version,ready_at=runtime.ready_at,
        invulnerable_until=runtime.invulnerable_until,scope=list(runtime.scope)if runtime.scope else None,events=list(runtime.events))

def validate_runtime(data,*,actor=None,policy=None):
    """Pure Store schema hook. Returns immutable parsed data,never writes."""
    if type(data)is not dict or set(data)!={'actor','policy','version','ready_at','invulnerable_until','scope','events'}:raise QlsRejected('qls_saved_runtime')
    owner=data['actor']
    if type(owner)is not int or not 0<owner<2**64 or(owner>>48)&15!=1 or(actor is not None and owner!=actor):raise QlsRejected('qls_saved_actor')
    if data['policy']is not None and(not isinstance(data['policy'],str)or not data['policy'].startswith('offline-')or len(data['policy'])>100):raise QlsRejected('qls_saved_policy')
    if type(data['version'])is not int or not 0<=data['version']<2**63:raise QlsRejected('qls_saved_version')
    for key in('ready_at','invulnerable_until'):
        if type(data[key])not in(int,float)or not math.isfinite(data[key])or not 0<=data[key]<=2**53:raise QlsRejected('qls_saved_time')
    scope=None if data['scope']is None else _scope(data['scope'],owner)
    events=data['events']
    if not isinstance(events,(tuple,list))or len(events)>128 or any(not isinstance(e,str)or not 0<len(e)<=256 for e in events)or len(set(events))!=len(events):raise QlsRejected('qls_saved_events')
    pristine=data['version']==0 and data['ready_at']==0 and data['invulnerable_until']==0 and not events
    if data['policy']is None and not pristine:raise QlsRejected('qls_saved_policy_missing')
    if policy is not None and data['policy']!=policy.name and not(data['policy']is None and pristine):raise QlsRejected('qls_saved_policy_mismatch')
    return QlsRuntime(data['version'],data['ready_at'],data['invulnerable_until'],scope,tuple(events))

@dataclass(frozen=True)
class QlsTransition:
    owner:int
    scope:tuple
    event_id:str
    expected_runtime:QlsRuntime
    next_runtime:QlsRuntime
    expected_powers:tuple
    damage_remaining:int
    changes:tuple=()
    packets:tuple=()
    feedback_damage:int|None=None
    reason:str='unchanged'
    revived:bool=False
    policy:str|None=None
    def power_changes(self):return {i:tuple(pair)for i,pair in self.changes}
    @property
    def after_state(self):return runtime_to_dict(self.next_runtime,self.owner,self.policy)

class QlsController:
    def __init__(self,actor,progress_provider,*,policy=None,runtime=None,clock=time.time):
        if type(actor)is not int or not 0<actor<2**64 or(actor>>48)&15!=1:raise QlsRejected('qls_owner')
        if not callable(progress_provider)or not callable(clock):raise QlsRejected('qls_providers')
        if policy is not None and type(policy)is not QlsPolicy:raise QlsRejected('explicit_local_qls_policy_required')
        self.actor=actor;self.progress_provider=progress_provider;self.policy=policy;self.clock=clock
        self._runtime_policy=policy.name if policy else None
        self.runtime=QlsRuntime()
        if runtime is not None:self._load(runtime)
    def _load(self,data):
        self.runtime=validate_runtime(data,actor=self.actor,policy=self.policy)
        self._runtime_policy=data['policy']or(self.policy.name if self.policy else None)
    def dump_runtime(self,plan=None):
        r=self.runtime if plan is None else plan.next_runtime
        return runtime_to_dict(r,self.actor,self.policy.name if self.policy else self._runtime_policy)
    def quote_damage(self,scope,event_id,damage,powers,expected_hp=None):
        return self._quote_damage_at(scope,event_id,damage,powers,expected_hp=expected_hp,runtime=self.runtime,at=None)

    def _quote_damage_at(self,scope,event_id,damage,powers,*,expected_hp,runtime,at):
        """顺序批次使用本owner的未提交runtime与显式墙上时刻。"""
        scope=_scope(scope,self.actor)
        if not isinstance(event_id,str)or not 0<len(event_id)<=256:raise QlsRejected('qls_event_identity')
        if type(damage)is not int or not 0<=damage<2**31:raise QlsRejected('qls_incoming_damage')
        hp=_pool(powers.get(0));mp=_pool(powers[1],positive=False)if 1 in powers else None
        if expected_hp is not None and tuple(expected_hp)!=hp:raise QlsRejected('qls_stale_expected_hp')
        expected=((0,hp),)+(((1,mp),)if mp else ())
        old=runtime;name=self.policy.name if self.policy else self._runtime_policy
        def unchanged(reason):return QlsTransition(self.actor,scope,event_id,old,old,expected,damage,reason=reason,policy=name)
        if self.policy is None:return unchanged('offline_policy_not_enabled')
        progress=copy.deepcopy(self.progress_provider());validate_progress(progress)
        row=progress['rows'].get(15)
        if not row or row['level']<8 or not progress['qls_enabled']:return unchanged('qls_not_owned_enabled')
        if hp[0]<=0:return unchanged('already_dead_not_a_rebirth_event')
        if event_id in old.events:raise QlsRejected('duplicate_qls_incoming_event')
        now=self.clock()if at is None else at
        if type(now)not in(int,float)or not math.isfinite(now)or now<0:raise QlsRejected('qls_clock')
        if damage and old.scope==scope and now<old.invulnerable_until:
            new=QlsRuntime(old.version+1,old.ready_at,old.invulnerable_until,old.scope,(*old.events,event_id)[-128:])
            return QlsTransition(self.actor,scope,event_id,old,new,expected,0,feedback_damage=0,reason='offline_god_king_invulnerability',policy=name)
        if damage<hp[0]or not damage:return unchanged('nonlethal')
        if now<old.ready_at:return unchanged('rebirth_cooldown')
        tier=max((t for t in self.policy.tiers if row['level']>=t.level),key=lambda t:t.level)
        changes=[(0,(max(1,hp[1]*tier.hp_numerator//tier.hp_denominator),hp[1]))]
        if tier.mp_numerator:
            if mp is None:raise QlsRejected('qls_restore_mana_requires_owned_mana')
            after=min(mp[1],mp[0]+mp[1]*tier.mp_numerator//tier.mp_denominator)
            if after!=mp[0]:changes.append((1,(after,mp[1])))
        new=QlsRuntime(old.version+1,now+self.policy.cooldown_seconds,now+tier.invulnerability_seconds,scope,(*old.events,event_id)[-128:])
        return QlsTransition(self.actor,scope,event_id,old,new,expected,0,tuple(changes),feedback_damage=damage,
            reason='offline_qls_rebirth',revived=True,policy=name)
    def validate(self,plan,oldpowers):
        return self._validate_against(plan,oldpowers,self.runtime)

    def _validate_against(self,plan,oldpowers,runtime):
        if type(plan)is not QlsTransition or plan.owner!=self.actor or plan.expected_runtime!=runtime:raise QlsRejected('qls_stale_transition')
        if plan.policy!=(self.policy.name if self.policy else self._runtime_policy):raise QlsRejected('qls_policy_changed')
        for index,pair in plan.expected_powers:
            if _pool(oldpowers.get(index),positive=index==0)!=pair:raise QlsRejected('qls_power_changed_before_commit')
        return True
    def committed(self,plan,retained_oldpowers):
        """Call ONLY after the owning Store's single successful durable commit."""
        self.validate(plan,retained_oldpowers);self.runtime=plan.next_runtime
    commit=committed
