"""Target-ground movement joins existing phase/Incoming transactions only."""
from native_career_incoming import Deferred
import native_career_target_motion_bridge as bridge
from native_career_target_motion import _operation


class AwaitIncomingGround(Deferred):
    def __init__(self,marker):
        self.marker=marker
        super().__init__([dict(kind='target_ground_wait',event=marker.event_id)])


def phase_prepare(owner,e,commit,raw,phase,*,shared_hits=None):
    if commit is None:return None
    facts=commit.phase.facts
    if shared_hits is not None:
        facts=dict(facts,shared_target_hp={q['target']:tuple(q['damage_plan']['new_hp'])
            for q in (*shared_hits,*commit.action.quotes)})
    value=bridge.begin_or_ready(owner,e,commit,facts,packet=raw,phase=phase,
        store_draft=commit.store)
    if isinstance(value,bridge.Prepared):bridge.validate_store_draft(value,commit.store)
    return value


def pending(value):return isinstance(value,bridge.Pending)


def installed(owner,e,value):
    if value is None:return []
    if isinstance(value,bridge.Unexecuted):
        owner.emit('career_target_motion_unexecuted',source_event=value.event_id,
            actions=list(value.unexecuted_deferred),damage_owner_committed=True)
        return []
    result=bridge.install(value,committed_store=owner.store.state)
    owner.emit('career_target_motion_committed',source_event=value.event_id,
        cancelled=result.get('cancelled',False),reason=result.get('reason'),arrival_verified=False,
        handled=list(result.get('handled_actions',())),skipped=list(result.get('skipped',())))
    return list(result['packets'])


def phase_waiting(e):
    return any(row['pending'].raw is not None for b in getattr(e,bridge.ATTR,{}).values()for row in b.rows.values())


def incoming_prepare(owner,e,transition,store_draft):
    if transition is None:return None
    if not any(_operation(action) is not None for action in transition.batch.actions):
        current=getattr(e,bridge.ATTR,{}).get(id(owner))
        if current is None or not any(row['pending'].raw is None and row['pending'].event_id==transition.event_id
                                     for row in current.rows.values()):return None
    facts=transition.controller._facts({i:(v,m)for i,v,m in transition.before_powers},
        transition.original_damage,transition.event_id)
    value=bridge.begin_or_ready(owner,e,transition,facts,store_draft=store_draft)
    if isinstance(value,bridge.Pending):raise AwaitIncomingGround(value)
    if isinstance(value,bridge.Prepared):bridge.validate_store_draft(value,store_draft)
    return value


def incoming_ready(owner,e):
    marker=getattr(owner,'_career_target_incoming_pending',None)
    if marker is None:return True
    b=getattr(e,bridge.ATTR,{}).get(id(owner))
    if b is None or marker.key not in b.rows:
        owner._career_target_incoming_pending=None
        return True
    ready=b.poll_ready(effects=True)
    if any(row.key==marker.key for row in ready):
        owner._career_target_incoming_pending=None
        return True
    return False


def tick(owner,e):return list(bridge.tick(e,owner=owner))if e is not None else []
def blocks_ai(owner,e,actor):return bool(e is not None and bridge.blocks_ai(e,owner,actor))
