"""Exact original910033/Radar activation; durable CD, no economic rewards.

The client renders its original mini-map. This adapter neither creates an
overlay nor grants the capability by writing a fabricated C63 attribute.
"""
import copy,hashlib,math,re,uuid
from functools import lru_cache
from cultivation_state import validate_json
from native_buff_protocol import build_buff_add,build_buff_remove
from skill_protocol import decode_cast_request,build_cast_visual_probe
from skill_support import build_cast_failure

KEY='hunting_detection'
SKILL=910033
BUFF=100015
LIFETIME_MS=600000
COOLDOWN_MS=3600000
MAX_RECEIPTS=4096

@lru_cache(maxsize=1)
def definition():
    from identity_hunting_radar_catalog import load_catalog
    return load_catalog()

def initial_state():return dict(version=1,ready_at_ms=0,last_ms=0,active={},receipts={})

def _scope(value):
    if type(value)is not dict or set(value)!={'actor','scene','map_id','connection'}:raise ValueError('radar scope fields')
    if any(type(value[k])is not int or value[k]<=0 for k in('actor','map_id'))or value['actor']>=2**64:raise ValueError('radar scope identity')
    if any(type(value[k])is not str or not 1<=len(value[k])<=256 for k in('scene','connection')):raise ValueError('radar scope token')
    return value

def validate_state(value):
    validate_json(value)
    if type(value)is not dict or set(value)!=set(initial_state())or type(value['version'])is not int or value['version']!=1:raise ValueError('radar state schema')
    for k in('ready_at_ms','last_ms'):
        if type(value[k])is not int or not 0<=value[k]<2**63:raise ValueError('radar epoch bounds')
    if type(value['receipts'])is not dict or len(value['receipts'])>MAX_RECEIPTS:raise ValueError('radar receipt bound')
    def row(r):
        if type(r)is not dict or set(r)!={'scope','started_ms','expires_ms','ready_at_ms','instance','receipt'}:raise ValueError('radar activation schema')
        _scope(r['scope'])
        if any(type(r[k])is not int or not 0<=r[k]<2**63 for k in('started_ms','expires_ms','ready_at_ms')):raise ValueError('radar activation time')
        if r['expires_ms']!=r['started_ms']+LIFETIME_MS or r['ready_at_ms']!=r['started_ms']+COOLDOWN_MS:raise ValueError('radar original duration')
        if type(r['instance'])is not int or not 0<r['instance']<2**32 or type(r['receipt'])is not str or re.fullmatch('[0-9a-f]{64}',r['receipt'])is None:raise ValueError('radar activation identity')
    for token,r in value['receipts'].items():
        if type(token)is not str or re.fullmatch('[0-9a-f]{64}',token)is None:raise ValueError('radar receipt token')
        row(r)
        if r['receipt']!=token or r['ready_at_ms']>value['ready_at_ms']or r['started_ms']>value['last_ms']:raise ValueError('radar receipt chronology')
    if type(value['active'])is not dict:raise ValueError('radar active map')
    if value['active']:
        row(value['active']);r=value['active']
        if value['receipts'].get(r['receipt'])!=r or value['ready_at_ms']!=r['ready_at_ms']:raise ValueError('radar active receipt mismatch')
    return copy.deepcopy(value)

def require_learned(core,catalog=None):
    from identity_catalog import IdentityCatalog
    from identity_core import validate_core
    from identity_effects import core_effects
    c=catalog or IdentityCatalog();validate_core(core,c)
    d=definition();needed=d['capability_index']['42']
    hunter=next((r for r in core['identities']if r['identity_id']==needed['identity_id']and r['identity_state']==2),None)
    if hunter is None or not any(t['talent_id']==needed['talent_id']and t['talent_level']>=needed['required_level']for t in hunter['talents']):raise ValueError('original learned 耳聪17 required')
    if SKILL not in core_effects(core,c)['skill_literals']:raise ValueError('original learned910033 required')
    return d

class HuntingDetection:
    def __init__(self,host,*,sample_provider,connection=None,cooldown_binding=None):
        self.h=host;self.c=host.c;self.sample_provider=sample_provider
        self.connection=connection or uuid.uuid4().hex
        self.binding=cooldown_binding;self._binding_checked=cooldown_binding is not None
    @property
    def state(self):return validate_state(self.h.state['activities'].get(KEY,initial_state()))
    def _now(self):
        now=self.h.clock()
        if type(now)not in(int,float)or not math.isfinite(now)or not 0<=now<2**53:raise ValueError('radar server clock')
        return max(int(now*1000),self.state['last_ms'])
    def _scope(self):return dict(actor=self.h.mall.actor,scene=self.c.npcs.scene,map_id=self.c.travel.location['map_id'],connection=self.connection)
    def _identity(self,state):
        p=copy.deepcopy(self.h.state);p['activities'][KEY]=validate_state(state);return p
    def _save(self,state):
        p=copy.deepcopy(self.h.mall.store.state);p.identity=self._identity(state)
        self.h.mall.store._commit(p);self.h.mall._restore()
    def _cd(self,now):
        from native_skill_cooldowns import binding,build_skill_cooldown
        if not self._binding_checked:
            self.binding=binding(SKILL);self._binding_checked=True
            if self.binding is None:self.h.emit('identity_hunting_radar_cd_ui_unavailable',skill=SKILL,reason='original derived CD binding not captured; backend CD retained')
        if self.binding is None:return []
        if self.binding['id']!=SKILL or self.binding['native_cd_ms']!=COOLDOWN_MS:raise ValueError('radar exact original CD binding required')
        return [build_skill_cooldown(self.binding,remaining_ms=max(0,min(COOLDOWN_MS,self.state['ready_at_ms']-now)),total_ms=COOLDOWN_MS)]
    def _revoke_reason(self,now,*,initial=False):
        from native_identity_hunting import hunting_instance

        a=self.state['active']
        if not a:return None
        if initial and a['scope']['connection']!=self.connection:return 'relogin'
        if now>=a['expires_ms']:return 'expired'
        if a['scope']!=self._scope():return 'scene_changed'
        if self.h.mall.store.state.powers[0][0]<=0:return 'dead'
        if not self.c.scene_ready or hunting_instance(self.c, self.h.mall.store) is None:return 'left_hunting_scene'
        try:require_learned(self.h.state['core'],self.h.catalog)
        except ValueError:return 'talent_revoked'
        return None
    def _reconcile(self,*,initial=False,force=False):
        now=self._now();state=self.state;a=state['active']
        reason='closed'if force and a else self._revoke_reason(now,initial=initial)
        if not reason:return []
        state['active']={};state['last_ms']=now;self._save(state)
        self.h.emit('identity_hunting_radar_revoked',reason=reason,ready_at_ms=state['ready_at_ms'])
        return [build_buff_remove(self.h.mall.actor,BUFF,a['instance'])]
    def initial(self):return [*self._reconcile(initial=True),*self._cd(self._now())]
    def close(self):return self._reconcile(force=True)
    def poll_replies(self):return self._reconcile()
    def _packets(self,request,now,*,active=True):
        packets=[build_cast_visual_probe(SKILL,self.h.mall.actor,request['request_flow'],routine=0x101),*self._cd(now)]
        a=self.state['active']
        if active and a and a['scope']==self._scope()and now<a['expires_ms']:
            packets.append(build_buff_add(self.h.mall.actor,BUFF,self.h.mall.actor,a['instance'],min(LIFETIME_MS,a['expires_ms']-now)))
        return packets
    def handle_request(self,mid,inner):
        from native_identity_hunting import hunting_instance

        if mid!=0x172:return None
        try:request=decode_cast_request(inner)
        except(ValueError,TypeError):return []
        if request['spell_id']!=SKILL:return None
        if int.from_bytes(inner[16:24],'big')!=self.h.mall.actor:return []
        cleanup=self._reconcile()
        try:
            self.h._ready();d=require_learned(self.h.state['core'],self.h.catalog)
            if hunting_instance(self.c, self.h.mall.store) is None:raise ValueError('radar native hunting scene required')
            if request['sequence_id']!=SKILL or request['interact_positions']:raise ValueError('radar owned self cast required')
            typ=request['target_type'];raw=bytes.fromhex(request['target_raw'])
            if typ in(1,5):
                if int.from_bytes(raw,'big')!=self.h.mall.actor:raise ValueError('radar target is not self')
            elif typ in(3,6):
                if request['selected_target_id']not in(0,self.h.mall.actor):raise ValueError('radar empty union requires unambiguous self context')
            else:raise ValueError('radar native self target selector required')
            # Native1A76D63..71 writes selected-tail(+53) independently from
            # method5's forced self target-union(+B) at1A76FCF..FE6. A selected
            # enemy is only a hint when the explicit union already targets self.
            if not all(math.isfinite(request[k])for k in('caster_direction','caster_level_direction')):raise ValueError('radar finite heading')
            scope=_scope(self._scope());state=self.state;now=self._now();key=hashlib.sha256(inner).hexdigest()
            if key in state['receipts']:
                # Never replay a stored600000ms packet or resurrect an old buff.
                return [*cleanup,*self._packets(request,now,active=state['active'].get('receipt')==key)]
            sample=self.sample_provider()
            if type(sample)is not dict or len(sample.get('physical_position',()))!=3 or len(sample.get('position',()))!=4 or any(type(v)not in(int,float)or not math.isfinite(v)for v in sample['physical_position']):raise ValueError('radar current native player sample required')
            if now<state['ready_at_ms']:raise ValueError('radar original one-hour cooldown')
            if len(state['receipts'])>=MAX_RECEIPTS:raise ValueError('radar receipts full')
            instance=int(key[:8],16)or 1
            a=dict(scope=scope,started_ms=now,expires_ms=now+d['skill']['buff_lifetime_ms'],ready_at_ms=now+d['skill']['cooldown_ms'],instance=instance,receipt=key)
            state.update(active=a,ready_at_ms=a['ready_at_ms'],last_ms=now);state['receipts'][key]=copy.deepcopy(a)
            new=self._identity(state)
            # No saved Buff add: replay must calculate remaining time, not600000.
            ack=build_cast_visual_probe(SKILL,self.h.mall.actor,request['request_flow'],routine=0x101)
            result=self.h._commit('hunting_radar_cast',dict(skill=SKILL,receipt=key),inner,self.h._plan(new,response=[ack]))
            self.h.emit('identity_hunting_radar_started',skill=SKILL,buff=BUFF,range=5000,expires_ms=a['expires_ms'],ready_at_ms=a['ready_at_ms'],behavior=1113,radar_all=False)
            return [*cleanup,*result,*self._cd(now),build_buff_add(self.h.mall.actor,BUFF,self.h.mall.actor,instance,LIFETIME_MS)]
        except ValueError as error:
            self.h.emit('identity_hunting_radar_rejected',reason=str(error))
            return [*cleanup,build_cast_failure(SKILL,request['request_flow']),*self._cd(self._now())]
