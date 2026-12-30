"""道生武曲命中后受方本人3秒不能格挡；LOCAL从唯一Store安装开始计时。"""
from dataclasses import dataclass,replace
import copy,hashlib,pickle
from native_career_mechanic_state import profile_fingerprint

ROOT=18105001;GROUP=18105100;SECONDS=3.
ATTR='_player_daosheng_wuqu';KEY='player_daosheng_cannot_block';_SEAL=object()
POLICY='LOCAL authenticated Daosheng Wuqu target cannot block3s from committed installation;no invented native Buff'


def _sha(value):return hashlib.sha256(pickle.dumps(value,protocol=5)).hexdigest()


@dataclass(frozen=True)
class Proposal:
    seal:object;owner:object;entry:object;relation:object;transition:object
    store:object;store_snapshot:object;before_store:object;before_state:dict
    scope:tuple;profile:str;nonce:object;generation:int;source_digest:str;signature:str
    def __deepcopy__(self,memo):return self


@dataclass(frozen=True)
class Lease:
    seal:object;owner:object;entry:object;scope:tuple;profile:str;nonce:object;row:dict;signature:str
    def __deepcopy__(self,memo):return self


def _signature(p):
    return _sha((id(p.owner),id(p.entry),id(p.relation),p.relation.token,id(p.transition),
        p.transition.payload_sha256,id(p.store),p.store_snapshot,id(p.before_store),p.before_state,
        p.scope,p.profile,p.nonce,p.generation,p.source_digest,POLICY))


def _lease_signature(p):return _sha((id(p.owner),id(p.entry),p.scope,p.profile,p.nonce,p.row,POLICY))


def _sealed(p):
    if type(p)is not Proposal or p.seal is not _SEAL or p.signature!=_signature(p):
        raise ValueError('道生武曲提案封印改变')


def prepare(owner,e,relation,transition,incoming,original,plan,proposed,source_facts,event_id):
    if relation.root!=ROOT or GROUP not in relation.source_snapshot.profile.get('_knack_deco_groups',()):return None
    from native_knack_effects import expand_groups
    if not set(expand_groups([GROUP]))<=set(relation.source_snapshot.profile['deco_ids']):
        raise ValueError('道生武曲需要原已提交诀要')
    from native_player_combat_daosheng import request_facts
    request_facts(relation,source_facts)
    from native_career_incoming import Controller,Transition,_SEAL as seal,_fingerprint,protect_incoming_dingli
    from native_career_action_owner import ActionsProposal
    if (type(transition)is not Transition or transition.seal is not seal
        or transition.payload_sha256!=_fingerprint(transition)or type(transition.effects)is not ActionsProposal
        or type(transition.controller)is not Controller or transition.controller.owner is not owner
        or transition.controller.entry is not e or transition.controller.player_source.relation is not relation
        or not any(s.controller is transition.controller and s.transition is transition for s in incoming.stages)
        or incoming.event_id!=event_id or relation.request_token!=event_id or incoming.scope!=transition.scope
        or original!=transition.controller.attack_quote or original['skill_id']!=ROOT
        or original['caster']!=relation.source.actor or original['target']!=e.actor
        or len(original['hits'])!=1 or type(original['hits'][0]['hit'])is not bool
        or plan['hits']!=protect_incoming_dingli(original,transition)['hits']
        or tuple(plan['new_hp'])!=incoming.hp_after
        or tuple(proposed.powers[0])!=incoming.hp_after):
        raise ValueError('道生武曲必须绑定原命中与受方唯一Store')
    if not original['hits'][0]['hit']:return None
    p=Proposal(_SEAL,owner,e,relation,transition,proposed,copy.deepcopy(proposed),owner.store.state,
        copy.deepcopy(e.state),tuple(incoming.scope),profile_fingerprint(e.profile),owner.c.session_nonce,
        e.generation,relation.daosheng,'')
    p=replace(p,signature=_signature(p));validate(p);return p


def validate(p):
    if p is None:return True
    _sealed(p);e=p.entry
    if (p.owner.store.state is not p.before_store or p.store!=p.store_snapshot or e.state!=p.before_state
        or e.scope!=p.scope or e.generation!=p.generation or profile_fingerprint(e.profile)!=p.profile
        or p.owner.c.active[0].entry_skills is not e or p.owner.c.session_nonce!=p.nonce
        or p.relation.daosheng!=p.source_digest):raise ValueError('道生武曲受方准备态改变')
    return True


def installed(p,*,committed_store):
    if p is None:return False
    _sealed(p);e=p.entry;t=p.transition
    receipt=getattr(e,'_career_incoming_receipts',{}).get(t.receipt)
    if (committed_store is not p.store or p.owner.store.state is not p.store or p.store!=p.store_snapshot
        or e.scope!=p.scope or e.generation!=p.generation or profile_fingerprint(e.profile)!=p.profile
        or p.owner.c.active[0].entry_skills is not e or p.owner.c.session_nonce!=p.nonce
        or not receipt or receipt['token']is not t.token or receipt.get('installed')is not True
        or t.effects.token not in getattr(e,'_career_action_installed',{})or receipt.get('daosheng_wuqu_installed')):
        raise ValueError('道生武曲须在准确唯一Store与职业效果安装之后')
    since=e.clock()
    row=dict(since=since,until=since+SECONDS,source=ROOT,source_actor=p.relation.source.actor,
        request=p.relation.request_token,source_digest=p.source_digest,scope=p.scope,policy=POLICY)
    lease=Lease(_SEAL,p.owner,e,p.scope,p.profile,p.nonce,copy.deepcopy(row),'')
    lease=replace(lease,signature=_lease_signature(lease))
    e.state.setdefault('status',{})[KEY]=row;setattr(e,ATTR,lease)
    receipt['daosheng_wuqu_installed']=True
    return True


def _active(owner,e,state,scope,now):
    p=getattr(e,ATTR,None)
    if p is None:return None
    if type(p)is not Lease or p.seal is not _SEAL or p.signature!=_lease_signature(p):
        raise ValueError('道生武曲受方凭据封印改变')
    row=(state or{}).get('status',{}).get(KEY)
    if (p.owner is not owner or p.entry is not e or p.scope!=tuple(scope)or e.scope!=p.scope
        or p.profile!=profile_fingerprint(e.profile)or p.owner.c.active[0].entry_skills is not e
        or p.owner.c.session_nonce!=p.nonce or not p.owner.c.scene_ready or not p.owner.active()
        or row!=p.row or not row['since']<=now<row['until']):return None
    return p


def incoming_facts(ctl,c):
    if c['powers'][0][0]<=0 or _active(ctl.owner,ctl.entry,ctl._base_state,c['scope'],c['now'])is None:return c
    out=dict(c,incoming_unblockable=True)
    out['fact_origins']=dict(c['fact_origins'],incoming_unblockable=POLICY)
    return out


def clear_action(e,action,state,context):
    if (e.profile['id']!=8 or action.get('source_root')!=19290001 or action['kind']!='clear_control'
        or action.get('all_removable_negative')is not True or action.get('kinds')!=['negative_statuses']
        or 19112100 not in e.profile.get('_knack_deco_groups',())):return False
    from native_knack_effects import expand_groups
    if not set(expand_groups([19112100]))<=set(e.profile['deco_ids']):raise ValueError('啄星辰武曲须来自已提交诀要')
    owner=getattr(e,'_career_cast_owner',None)
    if owner is None or _active(owner,e,state,context['scope'],context['now'])is None:return False
    state['status'].pop(KEY);return True


def prepare_revoke(e,state,scope):
    p=getattr(e,ATTR,None)
    if p is None:return state,None
    if (type(p)is not Lease or p.seal is not _SEAL or p.signature!=_lease_signature(p)
        or p.entry is not e or p.scope!=scope):raise ValueError('道生武曲生命周期凭据改变')
    out=copy.deepcopy(state)
    if out.get('status',{}).get(KEY)==p.row:out['status'].pop(KEY)
    return out,p


def revoked(e,p):
    if p is None:return False
    if (getattr(e,ATTR,None)is not p or p.signature!=_lease_signature(p)
        or (e.state or{}).get('status',{}).get(KEY)==p.row):raise ValueError('道生武曲生命周期草稿须先安装')
    delattr(e,ATTR);return True
