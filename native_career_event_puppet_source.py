"""已确认傀儡与已付款暴雨阶段的历史读取和同Store转交。"""
from dataclasses import dataclass
import copy,hashlib,pickle
from native_career_state_patch import _freeze
from native_career_puppet_owner import snapshot_ledger,_blob,_branch,LOCAL
from native_career_puppet_bridge import PuppetBridge,META
import native_career_tangmen_owned_channel as channel

_SEAL=object()

def _hash(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()

def _state_hash(value):return hashlib.sha256(repr(_freeze(value)).encode()).hexdigest()

def _bridge_stamp(bridge):
    life=bridge.lifecycle;c=bridge.owner.c
    return (id(bridge),id(life),id(bridge.connection),bridge.scope,bridge.nonce,
        id(c.shadow),id(c.active[0].entry_skills),id(c.profile),
        c.role['actor_id'],c.role['career'],c.role['model'],life.gender,
        life._binding(),life._static_binding,life._created(),life.policy,life._ledger,
        _blob(_branch(bridge.controller.state or{},4)),copy.deepcopy((bridge.controller.state or{}).get(META,{})),
        tuple(sorted(life._commits)),tuple(sorted(bridge._installed)),bridge._serial,
        tuple((k,id(v),v.packet,v.pending_event,v.at,id(v.connection))for k,v in bridge._sent.items()),
        tuple((k,id(v),v.signature)for k,v in bridge._jobs.items()))

def _channel_stamp(service):
    source=service.source
    proof=None if source is None else(id(source),id(source.seal),id(source.owner),id(source.entry),
        source.signature,channel._signature(source),id(source.commit.action.token),
        source.commit.action.token in getattr(service.e,'_career_action_installed',{}))
    return (id(service),service.root,proof,copy.deepcopy(service.done),copy.deepcopy(service.pending),
        copy.deepcopy(service.issued),service.next_at,service.owned,service.flow,service.epoch,
        service.generation,copy.deepcopy(service.mode),copy.deepcopy(service.remote_keys))

def _channels(entry):return tuple((s,_channel_stamp(s))for s in channel._services(entry))

@dataclass
class Capture:
    seal:object
    window:object
    bridge:object
    bridge_stamp:tuple
    channels:tuple
    ledger:str
    meta:dict
    signature:str
    installed_store:object=None
    installed_channels:object=None
    installed_headers:object=None

    def __deepcopy__(self,memo):return self

def _digest(source):
    return _hash((source.bridge_stamp,tuple(stamp for _,stamp in source.channels),source.ledger,source.meta))

def capture(window):
    bridge=getattr(window.owner.c,'puppet_bridge',None)
    if bridge is None:return None
    if(type(bridge)is not PuppetBridge or bridge.owner is not window.owner or bridge.controller is not window.entry
       or bridge.scope!=window.scope or bridge.lifecycle.policy!=LOCAL):
        raise ValueError('历史傀儡须绑定原PuppetBridge及实际发送确认策略')
    bridge._live()
    source=Capture(_SEAL,window,bridge,_bridge_stamp(bridge),_channels(window.entry),
        bridge.lifecycle._ledger,copy.deepcopy((window.before_state or{}).get(META,{})),'')
    source.signature=_digest(source)
    validate(source)
    return source

def validate(source):
    if source is None:return True
    w=source.window;b=source.bridge
    if(type(source)is not Capture or source.seal is not _SEAL or _digest(source)!=source.signature
       or getattr(w.owner.c,'puppet_bridge',None)is not b or b.owner is not w.owner or b.controller is not w.entry
       or b.scope!=w.scope or b.nonce!=getattr(w.owner.c,'session_nonce',None)
       or _bridge_stamp(b)!=source.bridge_stamp or _channels(w.entry)!=source.channels):
        raise ValueError('历史傀儡生命周期/发送回执/原付费阶段已改变')
    if b.lifecycle._binding()!=b.lifecycle._static_binding or _blob(_branch(w.before_state or{},4))!=source.ledger:
        raise ValueError('历史傀儡捕获未对应原已提交ledger')
    return True

def _paid(source,service):
    w=source.window;src=service.source;e=w.entry
    from native_career_sequence import _row_stamp
    cast=None if src is None else w.owner.casts.get((service.root,src.flow))
    if(src is None or src.seal is not channel._SEAL or src.owner is not w.owner or src.entry is not e
       or src.scope!=w.scope or src.profile!=w.profile or src.session!=source.bridge.nonce
       or src.signature!=channel._signature(src) or service.generation!=w.lifetime[1]
       or src.commit.action.token not in getattr(e,'_career_action_installed',{})
       or any(_row_stamp(e,service.root,service.root,st)!=stamp for st,stamp in zip(src.stages,src.row_stamps))
       or not cast or cast.get('charged')is not True or cast.get('entry_controller')!=id(e)
       or cast.get('entry_generation')!=src.generation):
        raise ValueError('历史暴雨须有原同场已付费施放及有限阶段凭据')
    return src

def admit(source):
    validate(source)
    if source is None:raise ValueError('历史傀儡缺少原生命周期捕获')
    return True

def augment(source,view,context):
    admit(source)
    if view.window is not source.window:raise ValueError('历史傀儡读取须属于原事件窗口')
    out=copy.deepcopy(context)
    puppet=snapshot_ledger(source.ledger,view.scope,LOCAL,view.at)
    if puppet is None:out.pop('puppet',None)
    else:
        pose=source.meta.get('confirmed')
        if(not pose or tuple(pose['wire'])!=tuple(puppet['position'])
           or pose['revision']!=puppet['revision']and puppet['pose_fresh']):
            raise ValueError('历史傀儡缺少原发送确认的物理地面对应')
        from native_career_puppet_bridge import POLICY
        puppet['position']=copy.deepcopy(pose['physical']);puppet['position_policy']=POLICY
        puppet['client_physics_observed']=False;out['puppet']=puppet
    lease=channel._lease(source.window.entry,view.state)
    if lease and view.at<lease['until']and not lease.get('transferred')and lease['mode']!='puppet_only':
        service=next((s for s,_ in source.channels if s.root==channel.ROOT),None)
        if service is None:raise ValueError('历史暴雨不能把纯状态当作实际已付款阶段')
        src=_paid(source,service)
        if src.until!=lease['until']:raise ValueError('历史暴雨期限与原已付款阶段不符')
    return out

def prepare(source,state,powers,at):
    if source is None:return None
    validate(source);operations=[]
    for service,_ in source.channels:
        if service.source is None:continue
        src=_paid(source,service)
        if powers[0][0]==0 or at>=src.until:
            operations.append((service,'cancel'));continue
        if service.root!=channel.ROOT:continue
        before=channel._lease(source.window.entry,source.window.before_state)
        after=channel._lease(source.window.entry,state)
        if before and before['mode']!='puppet_only'and after and after.get('transferred'):
            if(after['mode']!='puppet_only' or after['actor']!=source.bridge.lifecycle.shadow.actor
               or after['until']!=src.until):raise ValueError('历史暴雨转交改变原傀儡/付款期限')
            operations.append((service,'transfer'))
    return dict(operations=tuple(operations),state_sha=_state_hash(state),at=at,powers=copy.deepcopy(powers),
        signature=_hash((source.signature,tuple((id(s),op)for s,op in operations),_state_hash(state),at,powers)))

def fingerprint(source,result=None):
    if source is None:return None
    if _digest(source)!=source.signature:raise ValueError('历史傀儡捕获已被修改')
    return (source.signature,None if result is None else result['signature'])

def validate_result(source,result,state,powers,at):
    if source is None:return result is None
    expected=prepare(source,state,powers,at)
    if result!=expected:raise ValueError('历史傀儡转交未对应原事件最终提案')
    return True

def install(source,result,draft):
    if source is None:return
    validate(source);w=source.window
    if(source.installed_store is not None or w.owner.store.state is not draft or draft is w.before_store
       or w.final.token not in getattr(w.entry,'_career_action_installed',{})
       or _state_hash(w.entry.state)!=result['state_sha']):
        raise ValueError('历史傀儡转交须在原同一Store和ActionOwner完成后安装一次')
    for service,operation in result['operations']:
        if operation=='transfer':channel.install_event_transfer(service)
        else:service.cancel()
    source.installed_store=draft;source.installed_channels=_channels(w.entry)
    from native_career_event_read import _headers
    source.installed_headers=_headers(w.owner,w.entry)

def continuation_headers(window):
    source=window.puppet_source
    return window.headers if source is None else source.installed_headers

def continue_from(source,previous):
    if source is None and previous is None:return
    if(source is None or previous is None or previous.installed_store is not source.window.before_store
       or source.bridge is not previous.bridge or source.bridge_stamp!=previous.bridge_stamp
       or source.channels!=previous.installed_channels):
        raise ValueError('历史傀儡续窗须继承原已提交生命周期和阶段回执')
