"""有鱼、有兔和木飞虹已提交的首尾关系及离队补偿。

跟随关系来自原技能实际创建的FollowLink状态。游鱼或游兔中间成员退出时重接前驱与后继。
木飞虹乘客主动离开时，后段失去原前驱，前段继续联乘。
"""
from dataclasses import dataclass,replace
import copy
import uuid
from fashion_youyu_effects import JOIN,FOLLOW_JOINS,FOLLOW_LEAVES,AREA_SKILLS,_view_buffs
from fashion_follow_variants import BY_JOIN, BY_LEAVE
from fashion_youyu_peers import BOOK_DUETS,DIRECT_TARGET_SKILLS,FRESH_SECONDS,PAIRED_RELEASES
from fashion_paired_flight import ENTRIES as PAIRED_FLIGHT_ENTRIES, CANCEL as HELD_CANCEL
from native_follow_mode_fact import selection
from fashion_shangwan import ROOT as SHANGWAN,TRAIN_JOIN,TRAIN_LEAVE,TRAIN_BOARD,TRAIN_POSE,TRAIN_TAIL,TRAIN_LINK,TRAIN_EFFECTS


def _bindings(buffs,join):
    if join==TRAIN_JOIN:
        return tuple(row for row in buffs if row.packet is not None and
                     (row.id in TRAIN_EFFECTS and row.anchor==TRAIN_JOIN or
                      row.id in (TRAIN_POSE,TRAIN_TAIL) and row.anchor==SHANGWAN))
    variant=BY_JOIN[join]
    return tuple(row for row in buffs if row.id in variant.buffs and row.anchor in (variant.solo,join)
                 and row.packet is not None)


def _remove_bindings(actor,state,bindings):
    from fashion_speed_skills import YOUYU_CAUSES
    from native_buff_protocol import build_buff_remove
    rows=state['buffs'][str(actor)]
    causes=state['status'].get(YOUYU_CAUSES,{})
    packets=[]
    for binding in bindings:
        row=rows.get(str(binding.id))
        if (row is None or row['serial']!=binding.serial or row['source']!=binding.source
            or row.get('literal_native_add')!=binding.packet.hex()):
            raise ValueError('Follow neighbor Buff instance changed')
        del rows[str(binding.id)]
        packets.append(build_buff_remove(actor,binding.id,binding.serial))
        if causes.get(str(binding.id),{}).get('buff')==row:
            del causes[str(binding.id)]
    return packets


def _relink(snapshot,state,packets,bindings,source,now,join):
    from fashion_youyu_effects import _worker
    worker=_worker(snapshot,now)
    actor=snapshot.lease.actor
    for binding in bindings:
        previous=worker.serial
        worker.add_buff(state,actor,binding.id,0,packets,lifetime='cosmetic-scene',source=source,literal_book=True)
        if worker.serial==previous:raise ValueError('跟随状态无法重接')
        state['buffs'][str(actor)][str(binding.id)].update(literal_book_source=join,literal_book_anchor=join)
    return worker.serial


@dataclass(frozen=True)
class Member:
    lease:object
    entry:int
    scope:tuple
    profile:str
    buffs:tuple
    dispatcher:tuple|None


@dataclass(frozen=True)
class Group:
    token:str
    version:int
    members:tuple
    solo:object
    join:int=JOIN

    @property
    def head(self):return self.members[0]
    @property
    def tail(self):return self.members[-1]


@dataclass(frozen=True)
class Plan:
    owner:object
    effects:str
    before:Group|None
    after:Group|None
    source:object
    detached:Group|None=None


@dataclass
class Retirement:
    group:Group
    reason:str
    departed:object
    remaining:set


class Groups:
    def __init__(self,registry):
        self.registry=registry;self.active={};self.members={};self.reserved={};self.retirements={}

    def _member(self,side,join):
        s=side.snapshot
        return Member(s.lease,s.entry_id,tuple(s.context['scope']),s.profile_sha,
            _bindings(_view_buffs(side.state,s.lease.actor),join),
            selection(s.context))

    def current(self,lease):
        with self.registry.lock:
            token=self.members.get(lease.token)
            return self.active.get(token)

    def changed(self,lease,entry,scope,profile,buffs):
        with self.registry.lock:
            group=self.current(lease)
            if group is None:return False
            member=next(m for m in group.members if m.lease is lease)
            return(member.entry!=entry or member.scope!=tuple(scope)or member.profile!=profile
                or member.buffs!=_bindings(buffs,group.join))

    @staticmethod
    def _leave_index(group,lease):
        if group is None:return 0
        return next(i for i,member in enumerate(group.members) if member.lease is lease)

    def leave_participants(self,lease,*,snapshots=None):
        with self.registry.lock:
            group=self.current(lease)
            index=self._leave_index(group,lease)
            if not index:return (lease,)
            predecessor=group.members[index-1].lease
            if snapshots is not None and group.join in BY_JOIN and len(group.members)==2:
                head_snapshot=snapshots.get(predecessor.token)
                if head_snapshot is None or not 0<=self.registry.clock()-head_snapshot.observed_at<=FRESH_SECONDS:
                    # 跟随者可先离开。队首由原退组回执清理。
                    return (lease,)
            participants=(lease,predecessor)
            if group.join in BY_JOIN and index+1<len(group.members):
                participants+=(group.members[index+1].lease,)
            return participants

    def exit_effects(self,effects,snapshots):
        """Update the neighboring seats in the same transaction as leaving."""
        from fashion_youyu_effects import Side,_effects_hash,_check,_worker
        from fashion_speed_skills import YOUYU_CAUSES
        with self.registry.lock:
            if effects.skill not in FOLLOW_LEAVES:return effects
            group=self.current(effects.source.lease)
            train=effects.skill==TRAIN_LEAVE
            variant=BY_LEAVE.get(effects.skill)
            if group is None or group.join!=(TRAIN_JOIN if train else variant.join):return effects
            if len(self.leave_participants(effects.source.lease,snapshots=snapshots))==1:return effects
            index=self._leave_index(group,effects.source.lease)
            def snapshot_for(member,role):
                snapshot=snapshots.get(member.lease.token)
                if snapshot is None:raise ValueError(f'Follow {role} snapshot unavailable')
                _check(snapshot)
                if self.changed(snapshot.lease,snapshot.entry_id,snapshot.context['scope'],snapshot.profile_sha,
                                _view_buffs(snapshot.state,snapshot.lease.actor)):
                    raise ValueError(f'Follow {role} pose changed')
                return snapshot

            predecessor=group.members[index-1]
            snapshot=snapshot_for(predecessor,'predecessor')
            state=copy.deepcopy(snapshot.state);rows=state['buffs'][str(snapshot.lease.actor)]
            edges=(401826,2102175) if train else (variant.successor,variant.occupied_tail)
            departing=effects.source.lease.actor
            last=index==1 and (train or len(group.members)==2)
            bindings=predecessor.buffs if last else tuple(
                row for row in predecessor.buffs if row.id in edges and row.source==departing)
            if not last and len(bindings)!=2:raise ValueError('Follow predecessor edge markers missing')
            packets=_remove_bindings(snapshot.lease.actor,state,bindings)
            serial=snapshot.serial
            successor=group.members[index+1] if not train and index+1<len(group.members) else None
            now=self.registry.clock()
            if train:
                # The original exit script clears only the caller.
                worker=_worker(snapshot,now)
                actor=snapshot.lease.actor
                restore=(TRAIN_POSE,TRAIN_TAIL) if last else (TRAIN_TAIL,2102174)
                source=actor if last else rows[str(TRAIN_LINK)]['source']
                for bid in restore:
                    previous=worker.serial
                    worker.add_buff(state,actor,bid,0,packets,lifetime='cosmetic-scene',source=source,literal_book=True)
                    if worker.serial==previous:raise ValueError('木飞虹队尾状态无法恢复')
                    rows[str(bid)].update(literal_book_source=TRAIN_BOARD if last else TRAIN_JOIN,
                                          literal_book_anchor=SHANGWAN if last else TRAIN_JOIN)
                serial=worker.serial
            elif successor is not None:
                serial=_relink(snapshot,state,packets,bindings,successor.lease.actor,now,group.join)
            state['version']=snapshot.state['version']+1
            side=Side(snapshot,state,serial,tuple(packets))
            relation=('tail_leave',group.token,group.version,id(group),predecessor.lease.token)
            sides=(side,)
            if successor is not None:
                snapshot=snapshot_for(successor,'successor')
                state=copy.deepcopy(snapshot.state)
                bindings=tuple(row for row in successor.buffs if row.id in (variant.follower_pose,variant.link)
                               and row.source==departing)
                if len(bindings)!=2:raise ValueError('Follow successor edge markers missing')
                speed_buff=str(variant.follower_pose)
                cause=state['status'][YOUYU_CAUSES][speed_buff]
                successor_packets=_remove_bindings(snapshot.lease.actor,state,bindings)
                serial=_relink(snapshot,state,successor_packets,bindings,predecessor.lease.actor,now,group.join)
                # The same admitted follower keeps its speed modifier on the new pose instance.
                state['status'][YOUYU_CAUSES][speed_buff]=dict(cause,buff=copy.deepcopy(state['buffs'][str(snapshot.lease.actor)][speed_buff]))
                state['version']=snapshot.state['version']+1
                sides+=(Side(snapshot,state,serial,tuple(successor_packets)),)
                packets.extend(successor_packets)
                relation=('middle_leave',*relation[1:],successor.lease.token)
            value=replace(effects,sides=effects.sides+sides,shared_packets=effects.shared_packets+tuple(packets),relation=relation)
            return replace(value,signature=_effects_hash(value))

    def quote(self,effects):
        with self.registry.lock:
            source=effects.source.lease
            if effects.skill in FOLLOW_LEAVES:
                before=self.current(source);after=None;detached=None
                relation=TRAIN_JOIN if effects.skill==TRAIN_LEAVE else BY_LEAVE[effects.skill].join
                if before is not None and before.join!=relation:
                    raise ValueError('离队技能与当前跟随关系不符')
                index=self._leave_index(before,source)
                deferred_head=index and before.join in BY_JOIN and len(before.members)==2 and not effects.relation
                if index and not deferred_head:
                    predecessor=before.members[index-1]
                    participants=self.leave_participants(source)
                    kind='middle_leave' if len(participants)==3 else 'tail_leave'
                    if effects.relation!=(kind,before.token,before.version,id(before),*(lease.token for lease in participants[1:])):
                        raise ValueError('Follow leave requires the exact neighbor compensation')
                    side=next(s for s in effects.sides if s.snapshot.lease is predecessor.lease)
                    version=before.version+1
                    prefix=before.members[:index-1]+(self._member(side,before.join),)
                    if len(participants)==3:
                        successor=self._member(effects.sides[2],before.join)
                        after=replace(before,version=version,members=prefix+(successor,)+before.members[index+2:])
                    elif index>1:
                        after=replace(before,version=version,members=prefix)
                    if before.join==TRAIN_JOIN and index+1<len(before.members):
                        detached=replace(before,token=f'{before.token}:{version}',version=version,
                                         members=before.members[index+1:])
                elif effects.relation:raise ValueError('Youyu leaving group changed before reserve')
                return Plan(self,effects.signature,before,after,source,detached)
            if effects.skill in BOOK_DUETS|AREA_SKILLS|PAIRED_RELEASES.keys()|(DIRECT_TARGET_SKILLS-FOLLOW_JOINS)|PAIRED_FLIGHT_ENTRIES|{HELD_CANCEL}:
                return Plan(self,effects.signature,None,None,source)
            if effects.skill not in FOLLOW_JOINS or effects.target is None:raise ValueError('Follow relation requires original join/leave')
            join=effects.skill
            train=join==TRAIN_JOIN
            variant=BY_JOIN.get(join)
            target=effects.target.lease
            if any(source.token in row.remaining or target.token in row.remaining for row in self.retirements.values()):
                raise ValueError('Youyu prior group cleanup is still pending')
            if self.current(source)is not None:raise ValueError('Youyu source already belongs to a group')
            sides={side.snapshot.lease.token:side for side in effects.sides}
            follower=self._member(sides[source.token],join);predecessor=self._member(sides[target.token],join)
            edge=[row for row in effects.follow if row[:2]==(target.actor,source.actor)]
            actual=[row for row in follower.buffs if row.id==(TRAIN_LINK if train else variant.link) and row.source==target.actor]
            if len(edge)!=1 or len(actual)!=1 or edge[0][2]!=actual[0].serial:
                raise ValueError('Original Youyu script did not create the requested follower')
            before=self.current(target)
            if before is None:
                pose,anchor=(TRAIN_POSE,SHANGWAN) if train else (variant.solo_pose,variant.solo)
                origin=[row for row in effects.target.state['buffs'].get(str(target.actor),{}).values()
                        if row['id']==pose and row['source']==target.actor and row.get('literal_book_anchor')==anchor]
                if len(origin)!=1:raise ValueError('Youyu new head requires the original solo pose')
                solo=next(row for row in _view_buffs(effects.target.state,target.actor)if row.id==pose and row.packet is not None)
                after=Group(uuid.uuid4().hex,1,(predecessor,follower),solo,join)
            else:
                if before.join!=join:raise ValueError('跟随队伍类型不符')
                if before.tail.lease is not target:raise ValueError('Youyu selected actor is not the recorded tail')
                if before.tail.entry!=predecessor.entry or before.tail.scope!=predecessor.scope:
                    raise ValueError('Youyu selected tail lifetime changed')
                if self.changed(target,effects.target.entry_id,effects.target.context['scope'],
                                effects.target.profile_sha,_view_buffs(effects.target.state,target.actor)):
                    raise ValueError('Youyu selected tail pose changed')
                if len(before.members)>=100:raise ValueError('Original Youyu follow wire capacity exceeded')
                after=replace(before,version=before.version+1,members=before.members[:-1]+(predecessor,follower))
            return Plan(self,effects.signature,before,after,source)

    def reserve(self,effects,token):
        with self.registry.lock:
            plan=self.quote(effects)
            relation=plan.before if plan.before is not None else plan.after
            if relation is not None:
                key=relation.token
                if key in self.reserved:raise ValueError('Youyu group already has a relation transaction')
                self.reserved[key]=token
            return plan

    def validate(self,plan,effects,token):
        with self.registry.lock:
            if plan.owner is not self or plan.effects!=effects.signature:
                raise ValueError('Youyu relation draft changed')
            if plan.before is not None:
                if self.active.get(plan.before.token)is not plan.before or self.reserved.get(plan.before.token)!=token:
                    raise ValueError('Youyu group version retired before writer')
            elif plan.after is not None and self.reserved.get(plan.after.token)!=token:
                raise ValueError('Youyu new group reservation retired before writer')
            if effects.skill in FOLLOW_JOINS:
                if self.current(plan.source)is not None:raise ValueError('Youyu source membership changed before writer')
                if self.current(effects.target.lease)is not plan.before:
                    raise ValueError('Youyu target group changed before writer')
            elif effects.skill in FOLLOW_LEAVES and self.current(plan.source)is not plan.before:
                raise ValueError('Youyu leaving membership changed before writer')

    def apply(self,plan):
        # validate ran under the same Registry lock immediately before the
        # existing source writer. Only deterministic internal installs follow.
        if plan.before is not None:
            self.active.pop(plan.before.token)
            for member in plan.before.members:self.members.pop(member.lease.token)
        if plan.after is not None:
            self.active[plan.after.token]=plan.after
            for member in plan.after.members:self.members[member.lease.token]=plan.after.token
        group=plan.detached
        if group is None and plan.after is None and plan.before is not None:
            group=replace(plan.before,version=plan.before.version+1)
        if group is not None:
            self.retirements[group.token]=Retirement(group,'leave',plan.source,set(m.lease.token for m in group.members))

    def release(self,plan,token):
        with self.registry.lock:
            relation=plan.before if plan.before is not None else plan.after
            if relation is not None and self.reserved.get(relation.token)==token:
                del self.reserved[relation.token]

    def depart(self,lease,reason):
        with self.registry.lock:
            group=self.current(lease)
            if group is None:return ()
            pending=self.reserved.get(group.token)
            for member in group.members:self.members.pop(member.lease.token)
            del self.active[group.token]
            retired=replace(group,version=group.version+1)
            self.retirements[group.token]=Retirement(retired,reason,lease,set(m.lease.token for m in group.members))
            return (pending,)if pending is not None else ()

    def cleanup(self,lease):
        """Return only immutable own bindings; does not read another Entry."""
        with self.registry.lock:
            for token,row in tuple(self.retirements.items()):
                row.remaining.intersection_update(self.registry.peers)
                if not row.remaining:del self.retirements[token]
            return tuple((row.group,row.reason,next(m for m in row.group.members if m.lease is lease))
                for row in self.retirements.values()if lease.token in row.remaining)

    def cleaned(self,lease,token):
        """Own status feedback settled; not a native FollowLink teardown receipt."""
        with self.registry.lock:
            row=self.retirements[token];row.remaining.remove(lease.token)
            if not row.remaining:del self.retirements[token]
