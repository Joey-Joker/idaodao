"""双人动作的玩家可见性、邀请回执和一次性施放同意。

复用在线Registry的真实socket/owner lease。这里只在各自owner发送原玩家
579/583/7以及64CB/64CD；接受邀请只授予一次后续施放凭据，不添加Buff。
LOCAL：快照1秒、可见半径5000引擎单位、邀请10秒；64CE也须显式接受。
"""
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
import hashlib
import math,uuid
from native_raid_team import Registry,PeerLease,TeamRejected,MAX_OUTBOX
from native_raid_actor_protocol import build_enter,build_leave,build_move,build_stop
from actor_detail_protocol import SocialFields
from native_player_pk_regions import maincity_protection
from native_buff_protocol import build_buff_add,build_buff_remove,buff_add_with_remaining_lifetime
from native_career_speed_owner import decode as decode_speed,FIELDS as SPEED_FIELDS
from native_local_server import wire as transport
import fashion_youyu_protocol as protocol
import fashion_holding_hands as hands
import fashion_carry as carry
from fashion_sword_duet import ROOT as SWORD
from fashion_shangwan import ROOT as SHANGWAN, TRAIN_JOIN, TRAIN_POSE, TRAIN_TAIL, TRAIN_EFFECTS, TRAIN_GAZE
from fashion_target_transforms import BUFF_ROOTS, STATUSES as TRANSFORM_STATUSES, TRANSFORMS
from fashion_peach_skills import ANIMAL_BUFF_ROOTS
import fashion_buxiu as buxiu
import fashion_sheyue as cannon
import fashion_wenxin as wenxin
import fashion_couch as couch
from fashion_splash import ROOT_BY_CHILD as SPLASH_ACTIONS
from fashion_hammer import CHILDREN as HAMMER_ACTIONS
from fashion_star_stack import MEMBER as STAR_MEMBER, JOIN as STAR_JOIN, BASE_STATUSES as STAR_STATUSES
from fashion_follow_variants import BY_JOIN, FISH, POSE_ANCHORS, RABBIT
from fashion_dual_idle import SKILLS as DUAL_IDLE_SKILLS
from fashion_idle_slots import build_sync as build_idle_sync
from fashion_self_pose_visibility import visible_pose
from fashion_paired_flight import ENTRIES as PAIRED_FLIGHT_ENTRIES, PASSENGER_LINK, VIEW_BUFFS as PAIRED_FLIGHT_VIEWS

JOIN=FISH.join
LAIYI=20200711
BOOK_DUETS=frozenset((LAIYI,SWORD,protocol.YAOYAN,protocol.QIANYUAN,hands.ROOT,protocol.CLOCK_FLOWER,carry.ROOT,
                      protocol.SHUANGFEI,protocol.FLOWERS,*protocol.DUET_CHILDREN))
PAIRED_RELEASES={hands.RELEASE:hands,carry.RELEASE:carry}
UNLINK_VIEWS = PAIRED_FLIGHT_VIEWS | cannon.SEAT_CASTS.keys() | wenxin.SEAT_CASTS.keys() | couch.SEAT_POSES
INVITATION_SKILLS=BOOK_DUETS|frozenset(BY_JOIN)
DIRECT_TARGET_SKILLS=frozenset((protocol.SNOW,TRAIN_JOIN,protocol.XIANGSI_TRANSFER,*TRANSFORMS,*SPLASH_ACTIONS,*HAMMER_ACTIONS))|DUAL_IDLE_SKILLS
PLAYER_TARGET_SKILLS=INVITATION_SKILLS|DIRECT_TARGET_SKILLS
FRESH_SECONDS=1.
INVITE_SECONDS=10. # LOCAL；未把原客户端10.3的年龄单位冒称服务端秒。
VISIBLE_RADIUS=5000.
_SEAL=object()
SOURCE_SHA='69e4c67094b5e93066f12e3f8f0caeb0a41f7920d0f21ff87e215bdf7e56849c'
ROLE_FIELDS=('actor_id','name','model','career','level')
BUFFS=FISH.buffs
TIE_BUFFS=frozenset((400673,400676))


@lru_cache(maxsize=1)
def sources():
    path=Path(__file__).resolve().parent/'static/mall/fashion_resources/youyu_duet_follow_native_facts_20261112.json'
    if hashlib.sha256(path.read_bytes()).hexdigest()!=SOURCE_SHA:raise ValueError('有鱼原双方条件来源变更')
    protocol.sources()


@dataclass(frozen=True)
class Buff:
    id:int
    source:int
    serial:int
    anchor:int
    until:float
    packet:bytes|None=None
    source_binding:tuple|None=None
    flight_token:str|None=None


def _visible_add(row, now):
    packet = row.packet
    summon_seat = (row.id in cannon.SEAT_CASTS and row.anchor == cannon.ROOT
                   or row.id in wenxin.SEAT_CASTS and row.anchor == wenxin.ROOT)
    if packet[40] or not summon_seat and visible_pose(row.id, row.anchor) is None:
        return packet
    full = int.from_bytes(packet[41:45], 'big')
    remaining = max(1, round((row.until - now) * 1000))
    return buff_add_with_remaining_lifetime(packet, min(full, remaining))


@dataclass(frozen=True)
class View:
    scope:tuple
    generation:int
    role:tuple
    equipment:tuple
    speed_info:tuple
    powers:tuple
    physical:tuple
    position:tuple
    direction:float
    learned:frozenset
    buffs:tuple
    speed_packet:bytes|None=None
    social:SocialFields|None=None
    idle_slots:tuple|None=None
    air_movement:tuple|None=None
    native_air:bool|None=None
    passenger_follow:tuple|None=None
    on_foot_air_movement:tuple|None=None
    awaiting_air_motion:bool=False
    title_info:bytes|None=None

    @classmethod
    def create(cls,role,*,scope,generation,physical,position,direction,
               speed_info,powers,equipment,learned,buffs,speed_packet=None,social=None,idle_slots=None,air_movement=None,
               native_air=None,passenger_follow=None,on_foot_air_movement=None,awaiting_air_motion=False,title_info=None):
        build_enter(role,position,direction=direction,speed_info=speed_info,powers=powers,equipment=equipment,social=social,title_info=title_info)
        if(len(scope)!=4 or scope[0]!=role['actor_id'] or type(scope[2])is not str or not scope[2]
           or type(generation)is not int or generation<=0):
            raise ValueError('有鱼实际角色代次/场景/外观身份缺失')
        if(len(physical)!=4 or physical[3]!=position[3]
           or any(type(v)not in(int,float)or not math.isfinite(v)for v in physical[:3])):
            raise ValueError('有鱼实际原生物理坐标缺失')
        buffs=tuple(buffs)
        if any(type(row)is not Buff or row.source<=0 or row.serial<=0
               or math.isnan(row.until) or row.until<=0 for row in buffs):
            raise ValueError('有鱼原Buff来源凭据无效')
        return cls(tuple(scope),generation,tuple(role[k]for k in ROLE_FIELDS),tuple(equipment),tuple(speed_info),
                   tuple((index,tuple(pair))for index,pair in sorted(powers.items())),tuple(physical),tuple(position),
                   direction,frozenset(learned),buffs,speed_packet,social,
                   None if idle_slots is None else tuple(idle_slots) or (0,),air_movement,native_air,passenger_follow,
                   on_foot_air_movement,awaiting_air_motion,title_info)

    def __post_init__(self):
        for row in self.buffs:
            if row.packet is None:continue
            pose=row.anchor in POSE_ANCHORS.get(row.id,()) and row.source_binding is None
            tie=row.id in TIE_BUFFS and row.anchor==protocol.QIANYUAN and row.source_binding is not None
            hand=row.id in hands.BUFFS and row.anchor==hands.ROOT and row.source_binding is not None
            carried=row.id in carry.POSES and row.anchor==carry.ROOT and row.source_binding is not None
            flight=(row.id in PAIRED_FLIGHT_VIEWS and row.anchor in PAIRED_FLIGHT_ENTRIES
                    and row.source_binding is not None and row.source_binding[1][0]==row.source
                    and row.source!=self.scope[0])
            train=(row.id in TRAIN_EFFECTS and row.anchor==TRAIN_JOIN or
                   row.id in (TRAIN_POSE,TRAIN_TAIL) and row.anchor==SHANGWAN and row.source==self.scope[0])
            animal=(row.id in ANIMAL_BUFF_ROOTS and ANIMAL_BUFF_ROOTS[row.id]==row.anchor
                    and row.source==self.scope[0])
            transform=(row.source_binding is None and
                       (row.id in BUFF_ROOTS and BUFF_ROOTS[row.id]==row.anchor or animal))
            immortal=row.id in buxiu.BUFFS and row.anchor==buxiu.ROOT and row.source_binding is None
            star=(row.id==STAR_MEMBER and row.anchor==STAR_JOIN and row.source_binding is None
                  and row.source>>48==2)
            cannon_seat = (row.id in cannon.SEAT_CASTS and row.anchor == cannon.ROOT
                           and row.source_binding is None and row.source >> 48 == 2)
            wenxin_seat = (row.id in wenxin.SEAT_CASTS and row.anchor == wenxin.ROOT
                           and row.source_binding is None and row.source >> 48 == 2)
            self_pose=(visible_pose(row.id,row.anchor)
                       if row.source==self.scope[0] and row.source_binding is None else None)
            statuses=(hands.STATUSES if hand else carry.STATUSES if carried else TRANSFORM_STATUSES if transform
                      else buxiu.STATUSES if immortal and row.id in buxiu.FORMS
                      else TRAIN_GAZE if train and row.id==1007 else STAR_STATUSES if star else ())
            lifetime = buxiu.DURATION_MS if immortal else 0
            if cannon_seat:
                statuses, lifetime = cannon.seat_recipe(row.id)
            if wenxin_seat:
                statuses, lifetime = wenxin.seat_recipe(row.id)
            if self_pose is not None:
                statuses, lifetimes = self_pose
                lifetime = int.from_bytes(row.packet[41:45], 'big')
                if lifetime not in lifetimes or math.isfinite(row.until) != bool(lifetime):
                    raise ValueError('旁观时装姿态时长与原始数据不符')
            if(not(pose or tie or hand or carried or flight or train or transform or immortal or star
                   or cannon_seat or wenxin_seat or self_pose is not None) or row.packet!=build_buff_add(
                self.scope[0],row.id,row.source,row.serial,lifetime,
                statuses=statuses,run_forever=lifetime==0)):
                raise ValueError('双人动作原持续状态包不符')
        if self.speed_packet is not None:
            speed=decode_speed(self.speed_packet)
            if speed['actor']!=self.scope[0]or tuple(speed[k]for k in SPEED_FIELDS)!=self.speed_info:
                raise ValueError('有鱼原角色DA3与发表速度不符')

    @property
    def enter(self):
        return build_enter(dict(zip(ROLE_FIELDS,self.role)),self.position,direction=self.direction,
                           speed_info=self.speed_info,powers=dict(self.powers),equipment=self.equipment,
                           maincity_protect=self.maincity_protect,social=self.social,title_info=self.title_info)
    @property
    def maincity_protect(self):return maincity_protection(self.scope,self.physical)
    @property
    def alive(self):return dict(self.powers)[0][0]>0
    @property
    def speed(self):return self.speed_info[0]
    def key(self,lease):return (lease.token,self.scope,self.generation,self.role,self.equipment)
    def pose(self):return (self.position,self.direction,self.speed)
    def move(self,previous,*,air_movement):
        points=(previous,self.position)
        air=None
        if air_movement is not None:
            z_factor,air=air_movement
            if z_factor==1:
                # The original BC_MOVE air consumer always doubles Z.
                points=tuple((x,y,math.trunc(z/2),layer) for x,y,z,layer in points)
        return build_move(self.scope[0],points,self.direction,speed=self.speed,air=air)


@dataclass(frozen=True)
class Invite:
    token:str
    inviter:PeerLease
    target:PeerLease
    skill:int
    inviter_key:tuple
    target_key:tuple
    target_pose:tuple
    opaque:int
    expires:float


@dataclass(frozen=True)
class Approval:
    seal:object
    invite:Invite


@dataclass(frozen=True)
class Frame:
    seal:object
    service:object
    recipient:PeerLease
    binding:tuple
    kind:str
    subject:PeerLease
    subject_key:tuple
    pose:tuple|None
    packet:bytes
    invitation:Invite|None=None
    result:int|None=None
    buff:Buff|None=None
    speed_info:tuple|None=None
    at:float|None=None
    visibility_entry:str|None=None
    move_mode:int=0
    current:object|None=None


class Packet(bytes):
    def __new__(cls,frame):
        value=super().__new__(cls,frame.packet);value.frame=frame
        return value


class ActorCast(bytes):
    """A local cast whose visual is shared after the actor's socket write."""
    def __new__(cls, packet, entry, *, visual=None, current=None, pose=None):
        value = super().__new__(cls, packet)
        value.visual = packet if visual is None else visual
        value.entry = entry
        value.scope = entry.scope
        value.cancellation = entry.cancellation_serial
        value.current = current
        value.pose = pose
        return value


class Peers:
    def __init__(self,registry):
        if type(registry)is not Registry:raise ValueError('有鱼必须使用真实在线Registry')
        sources()
        self.registry=registry;self.views={};self.shown={};self.shown_entries={};self.pending={}
        registry.cannon_views.peers = self
        registry.wenxin_views.peers = self
        registry.fish_views.peers = self
        registry.couch_views.peers = self
        self.dead_participants=set()
        self.shown_buffs={};self.shown_speed={};self.committed_buffs={};self.committed_speed={}
        self.shown_social={}
        self.shown_idle={}
        self.shown_titles={}
        self.visual_cues={}
        self.invites={};self.approvals={};self.invited=set();self.resumed=set()

    def _view(self,lease,*,owner=False,fresh=True):
        peer=self.registry._peer(lease,owner=owner)
        value=self.views.get(lease.token)
        if value is None:raise TeamRejected('有鱼当前角色尚未发布原生快照')
        view,at=value
        expected=(lease.actor,peer.member['map_id'],peer.scene,peer.member.get('instance',0))
        if not peer.ready or view.scope!=expected or fresh and not 0<=self.registry.clock()-at<=FRESH_SECONDS:
            raise TeamRejected('有鱼角色快照已经过期或换场景')
        overlay=self.committed_buffs.get(lease.token)
        if overlay is not None and overlay[0]==view.key(lease):
            from dataclasses import replace
            view=replace(view,buffs=overlay[1])
        speed=self.committed_speed.get(lease.token)
        if speed is not None and speed[0]==view.key(lease):
            from dataclasses import replace
            view=replace(view,speed_info=speed[2],speed_packet=speed[1])
        return view

    def publish(self,lease,view):
        with self.registry.lock:
            peer=self.registry._peer(lease,owner=True)
            if view is None:self.views.pop(lease.token,None)
            else:
                if type(view)is not View or view.scope!=(lease.actor,peer.member['map_id'],peer.scene,peer.member.get('instance',0)):
                    raise TeamRejected('有鱼发布快照与真实连接不符')
                old=self.views.get(lease.token)
                if old is not None and old[0].scope!=view.scope:
                    self.shown.pop(lease.token,None);self.shown_entries.pop(lease.token,None)
                    self.shown_social.pop(lease.token,None)
                    self.shown_idle.pop(lease.token,None)
                    self.pending.pop(lease.token,None)
                self.views[lease.token]=(view,self.registry.clock())
            self.committed_buffs.pop(lease.token,None)
            self.committed_speed.pop(lease.token,None)
            self._prune()

    def _visible(self,a,b):
        return(a.alive and b.alive and a.scope[1]==b.scope[1] and a.scope[3]==b.scope[3]
               and a.physical[3]==b.physical[3]
               and math.dist(a.physical[:3],b.physical[:3])<=VISIBLE_RADIUS)

    def _wanted(self,lease):
        own=self._view(lease,owner=True);wanted={}
        for token,(view,at)in self.views.items():
            if token==lease.token:continue
            peer=self.registry.peers.get(token)
            if peer is None:continue
            try:current=self._view(peer.lease)
            except TeamRejected:continue
            if self._visible(own,current):wanted[current.key(peer.lease)]=(peer.lease,current)
        return own,wanted

    def source_active(self,binding):
        token,scope=binding
        peer=self.registry.peers.get(token)
        return (peer is not None and peer.ready and peer.connection.fileno()>=0
                and (peer.lease.actor,peer.member['map_id'],peer.scene,peer.member.get('instance',0))==scope)

    def _move(self, subject, view, previous):
        previous_mode = previous[3]
        motion = view.air_movement
        grounded = view.native_air is False
        if view.passenger_follow is None:
            if view.awaiting_air_motion:
                return None
            if motion is None:
                now = self.registry.clock()
                if any(row.id in carry.CARRIERS and row.anchor == carry.ROOT and row.until > now
                       and row.source_binding is not None and row.source_binding[0] not in self.dead_participants
                       and self.source_active(row.source_binding) for row in view.buffs):
                    motion = view.on_foot_air_movement
                    if motion is None and view.native_air is not False:
                        return None
        else:
            source, serial, z_factor = view.passenger_follow
            now = self.registry.clock()
            follow = next((row for row in view.buffs if row.id == PASSENGER_LINK and row.source == source
                           and row.serial == serial and row.flight_token is not None and row.until > now), None)
            if follow is None or not self.source_active(follow.source_binding):
                return None
            token, scope = follow.source_binding
            try:
                leader = self._view(self.registry.peers[token].lease)
            except TeamRejected:
                return None
            if leader.scope != scope or not self._visible(leader, view) or not any(
                    row.id == 18090 and row.flight_token == follow.flight_token and row.until > now
                    and row.source_binding == (subject.token, view.scope) for row in leader.buffs):
                return None
            if leader.air_movement is not None:
                motion = z_factor, leader.air_movement[1]
            elif leader.native_air is not False:
                return None
            else:
                grounded = True

        mode = 0 if motion is None else motion[1][0]
        if previous[:2] == view.pose()[:2] and previous_mode == mode:
            return None
        if mode == 0 and previous_mode and previous[0] == view.position:
            if not grounded:
                return None
            return mode, build_stop(view.scope[0], view.position, view.direction)
        return mode, view.move(previous[0], air_movement=motion)

    def _desired_buffs(self,lease,viewer,view,wanted,shown):
        now=self.registry.clock()
        desired={}
        for row in view.buffs:
            if row.packet is None or row.until<=now:continue
            if row.id==STAR_MEMBER and self.registry.star_stacks.select(lease,viewer.scope,row.source) is None:continue
            if row.id in cannon.SEAT_CASTS and not self.registry.cannon_views.pose_visible(lease,viewer,view,row):
                continue
            if row.id in wenxin.SEAT_CASTS and not self.registry.wenxin_views.pose_visible(lease,viewer,view,row):
                continue
            if row.anchor == couch.ROOT and row.id in couch.SEAT_POSES and not self.registry.couch_views.pose_visible(lease,viewer,view,row):
                continue
            binding=row.source_binding
            if binding is not None:
                if not self.source_active(binding):continue
                if binding[0]!=lease.token and not any(key[:2]==binding and key in shown for key in wanted):
                    continue
            desired[row.id]=row
        return desired

    def has_summon_pose(self, lease, source, anchor, poses):
        shown = self.shown_buffs.get(lease.token, {})
        return any(row.anchor == anchor and row.id in poses and row.source == source
                   for rows in shown.values() for row in rows.values())

    def _pose_buffs(self,view,variant):
        now=self.registry.clock()
        return tuple(sorted((row for row in view.buffs if row.id in variant.poses and row.until>now
                     and row.anchor in (variant.solo,variant.join) and row.packet is not None),key=lambda row:row.id))

    def _pair(self,inviter,target,skill):
        a=self._view(inviter);b=self._view(target)
        if inviter is target or inviter.actor==target.actor:raise TeamRejected('双人动作不能邀请自己')
        if skill==carry.ROOT and int(a.role[2][:8],16)==1 and int(b.role[2][:8],16)==0:
            raise TeamRejected('抱情原邀请不允许女性发起抱起男性')
        if not self._visible(a,b):raise TeamRejected('双人动作双方未处于同一可见场景')
        if skill not in a.learned:raise TeamRejected('双人动作发起者尚未有效学会该技能')
        if(b.key(target)not in self.shown.get(inviter.token,{})
           or a.key(inviter)not in self.shown.get(target.token,{})):
            raise TeamRejected('双人动作的双方玩家入场尚未交付')
        pose=()
        if skill in BY_JOIN:
            variant=BY_JOIN[skill]
            other=RABBIT if variant is FISH else FISH
            name='有鱼' if variant is FISH else '有兔'
            own={row.id for row in a.buffs if row.until>self.registry.clock()}
            pose=self._pose_buffs(b,variant)
            if own.intersection((variant.follower_pose,variant.leader_pose,*other.poses))or not pose:
                raise TeamRejected(name+'原加入姿态条件不满足')
            if any(self.shown_buffs.get(inviter.token,{}).get(b.key(target),{}).get(row.id)!=row for row in pose):
                raise TeamRejected(name+'目标原姿态尚未交付')
        if skill==TRAIN_JOIN:
            pose=tuple(row for row in b.buffs if row.id==TRAIN_TAIL and row.packet is not None
                       and row.until>self.registry.clock() and row.anchor in (SHANGWAN,TRAIN_JOIN))
            if not pose or self.shown_buffs.get(inviter.token,{}).get(b.key(target),{}).get(TRAIN_TAIL)!=pose[0]:
                raise TeamRejected('目标木飞虹尚未开放联乘')
        return a,b,pose

    def _valid(self,invitation):
        if self.registry.clock()>=invitation.expires:raise TeamRejected('双人动作邀请已过期')
        a,b,pose=self._pair(invitation.inviter,invitation.target,invitation.skill)
        if(a.key(invitation.inviter)!=invitation.inviter_key or b.key(invitation.target)!=invitation.target_key
           or pose!=invitation.target_pose):raise TeamRejected('双人动作邀请所属角色或姿态已变更')
        return a,b

    def _prune(self):
        for token in self.views.keys()|self.shown.keys():
            if token not in self.registry.peers:
                self.views.pop(token,None);self.shown.pop(token,None);self.shown_entries.pop(token,None)
                self.shown_social.pop(token,None)
                self.shown_idle.pop(token,None)
                self.shown_titles.pop(token,None)
                self.pending.pop(token,None)
                self.shown_buffs.pop(token,None);self.shown_speed.pop(token,None);self.committed_buffs.pop(token,None)
                self.committed_speed.pop(token,None)
        now = self.registry.clock()
        for token, frames in tuple(self.visual_cues.items()):
            live = [frame for frame in frames if now - frame.at <= FRESH_SECONDS
                    and frame.subject.token in self.registry.peers]
            if token in self.registry.peers and live:
                self.visual_cues[token] = live
            else:
                del self.visual_cues[token]
        for token,invitation in tuple(self.invites.items()):
            try:self._valid(invitation)
            except TeamRejected:
                self.invites.pop(token);self.approvals.pop(token,None)
                self.invited.discard(token);self.resumed.discard(token)
        for token,frames in tuple(self.pending.items()):
            self.pending[token]=[frame for frame in frames if frame.invitation.token in self.invites]

    def _frame(self,recipient,view,kind,subject,key,packet,*,pose=None,invitation=None,result=None,buff=None,speed_info=None,at=None,visibility_entry=None,move_mode=0,current=None):
        return Frame(_SEAL,self,recipient,view.key(recipient),kind,subject,key,pose,packet,
                     invitation,result,buff,speed_info,at,visibility_entry,move_mode,current)

    def prop_stop(self, lease, source, packet):
        with self.registry.lock:
            try:
                owner = self._view(lease, owner=True)
            except TeamRejected:
                return
            if owner.scope != source.scope:
                return
            key = owner.key(lease)
            for token, shown in self.shown_buffs.items():
                pose = shown.get(key, {}).get(source.buff)
                if pose is None or pose.serial != source.serial or pose not in owner.buffs:
                    continue
                peer = self.registry.peers.get(token)
                if peer is None:
                    continue
                try:
                    viewer = self._view(peer.lease)
                except TeamRejected:
                    continue
                if self._visible(owner, viewer):
                    frame = self._frame(peer.lease, viewer, 'prop_stop', lease, key, packet,
                                        buff=pose, at=self.registry.clock())
                    self.visual_cues.setdefault(token, []).append(frame)

    def actor_cast(self, lease, scope, packet, *, current=None, pose=None):
        with self.registry.lock:
            try:
                owner = self._view(lease, owner=True)
            except TeamRejected:
                return
            if owner.scope != scope:
                return
            buff = None
            if pose is not None:
                buff = next((row for row in owner.buffs if (row.id, row.serial) == pose), None)
                if buff is None:
                    return
            key = owner.key(lease)
            now = self.registry.clock()
            for token, shown in self.shown_entries.items():
                if key not in shown:
                    continue
                peer = self.registry.peers.get(token)
                if peer is None:
                    continue
                try:
                    viewer = self._view(peer.lease)
                except TeamRejected:
                    continue
                if self._visible(owner, viewer):
                    frame = self._frame(peer.lease, viewer, 'actor_cast', lease, key, packet,
                                        at=now, visibility_entry=shown[key], current=current, buff=buff)
                    self.visual_cues.setdefault(token, []).append(frame)

    def _visual_cue_current(self, lease, own, wanted, frame):
        source = wanted.get(frame.subject_key)
        if frame.binding != own.key(lease) or source is None:
            return False
        if frame.kind == 'actor_cast':
            if (self.shown_entries.get(lease.token, {}).get(frame.subject_key) != frame.visibility_entry
                    or frame.current is not None and not frame.current()):
                return False
            if frame.buff is None:
                return True
            return (frame.buff in source[1].buffs and frame.buff.until > self.registry.clock()
                    and (self.registry.wenxin_views.owner_pose_visible(lease, own, source[1], frame.buff)
                         or self._desired_buffs(lease, own, source[1], wanted,
                                                self.shown.get(lease.token, {})).get(frame.buff.id) == frame.buff
                         and self.shown_buffs.get(lease.token, {}).get(frame.subject_key, {}).get(frame.buff.id) == frame.buff))
        return (frame.buff in source[1].buffs and frame.buff.until > self.registry.clock()
                and self.shown_buffs.get(lease.token, {}).get(frame.subject_key, {}).get(frame.buff.id) == frame.buff)

    def poll(self,lease):
        with self.registry.lock:
            self.registry._peer(lease,owner=True);self._prune()
            try:own,wanted=self._wanted(lease)
            except TeamRejected:return []
            shown=self.shown.get(lease.token,{});frames=[]
            shown_buffs=self.shown_buffs.get(lease.token,{})
            unlink_frames=[]
            if lease.token in self.visual_cues:
                cues = [frame for frame in self.visual_cues[lease.token]
                        if self._visual_cue_current(lease, own, wanted, frame)]
                self.visual_cues[lease.token] = cues
                frames.extend(frame for frame in cues if frame.kind == 'prop_stop')
            for key,(subject,_)in shown.items():
                if key not in wanted:
                    for row in shown_buffs.get(key,{}).values():
                        if row.id in UNLINK_VIEWS:
                            unlink_frames.append(self._frame(lease,own,'buff_remove',subject,key,
                                build_buff_remove(subject.actor,row.id,row.serial),buff=row))
                    frames.append(self._frame(lease,own,'leave',subject,key,build_leave(subject.actor)))
            for key,(subject,view)in wanted.items():
                if key not in shown:
                    frames.append(self._frame(lease,own,'enter',subject,key,view.enter,pose=view.pose()))
                else:
                    move = self._move(subject, view, shown[key][1])
                    if move is not None:
                        mode, packet = move
                        frames.append(self._frame(lease,own,'move',subject,key,packet,pose=view.pose(),move_mode=mode))
                delivered=shown_buffs.get(key,{})
                desired=self._desired_buffs(lease,own,view,wanted,shown)
                for bid,row in delivered.items():
                    if desired.get(bid)!=row:
                        outgoing=unlink_frames if bid in UNLINK_VIEWS else frames
                        outgoing.append(self._frame(lease,own,'buff_remove',subject,key,build_buff_remove(subject.actor,bid,row.serial),buff=row))
                for bid,row in desired.items():
                    if delivered.get(bid)!=row:
                        at = self.registry.clock()
                        frames.append(self._frame(lease,own,'buff_add',subject,key,_visible_add(row,at),buff=row,at=at))
                if(key in shown and view.speed_packet is not None
                   and self.shown_speed.get(lease.token,{}).get(key)!=view.speed_info):
                    frames.append(self._frame(lease,own,'speed',subject,key,view.speed_packet,speed_info=view.speed_info))
                if (key in shown and view.social is not None
                        and self.shown_social.get(lease.token,{}).get(key)!=view.social):
                    frames.append(self._frame(lease,own,'social',subject,key,view.social.update(subject.actor)))
                if (key in shown and view.title_info is not None
                        and self.shown_titles.get(lease.token,{}).get(key)!=view.title_info):
                    from title_actor_protocol import update
                    frames.append(self._frame(lease,own,'title',subject,key,update(subject.actor,view.title_info)))
                if view.idle_slots is not None and self.shown_idle.get(lease.token,{}).get(key)!=view.idle_slots:
                    frames.append(self._frame(lease,own,'idle_slots',subject,key,build_idle_sync(subject.actor,view.idle_slots)))
            frames.extend(frame for frame in self.visual_cues.get(lease.token, ()) if frame.kind == 'actor_cast')
            # Removing linked flight and seat poses can still resolve the other entity by RID.
            return unlink_frames+frames+list(self.pending.get(lease.token,()))

    def request(self,lease,mid,packet):
        value=protocol.decode_request(mid,packet,lease.actor)
        with self.registry.lock:
            self.registry._peer(lease,owner=True);self._prune()
            skill=value['skill']
            if skill not in INVITATION_SKILLS:raise TeamRejected('该技能没有双人邀请路由')
            peer=self.registry.peers.get(self.registry.actors.get(value['peer']))
            if peer is None:raise TeamRejected('有鱼目标没有真实在线连接')
            if mid==protocol.ANSWER:return self._answer(lease,peer.lease,value)
            a,b,pose=self._pair(lease,peer.lease,skill)
            if any(inv.inviter is lease for inv in self.invites.values()):raise TeamRejected('有鱼已有待完成邀请')
            queued=self.pending.get(peer.lease.token,[])
            if len(queued)>=MAX_OUTBOX:raise TeamRejected('有鱼接收者出站队列已满')
            inv=Invite(uuid.uuid4().hex,lease,peer.lease,skill,a.key(lease),b.key(peer.lease),
                       pose,value['opaque'],self.registry.clock()+INVITE_SECONDS)
            # 64CE原特殊条件意义未闭合；沿共同原回调的普通显式同意，不猜自动接受。
            reply=protocol.notification(protocol.INVITED,inv.opaque,lease.actor,skill)
            frame=self._frame(peer.lease,b,'invited',lease,a.key(lease),reply,invitation=inv)
            self.invites[inv.token]=inv;self.pending.setdefault(peer.lease.token,[]).append(frame)
            return inv

    def _answer(self,lease,inviter,value):
        matches=[inv for inv in self.invites.values()if inv.target is lease and inv.inviter is inviter and inv.skill==value['skill']]
        if len(matches)!=1:raise TeamRejected('有鱼不存在本双方的待答邀请')
        inv=matches[0];a,b=self._valid(inv)
        if inv.token not in self.invited or inv.token in self.approvals:
            raise TeamRejected('有鱼邀请尚未送达或已经答复')
        if value['result']not in(0,1,-197003):raise TeamRejected('有鱼原答复类型无效')
        if len(self.pending.get(inviter.token,()))>=MAX_OUTBOX:raise TeamRejected('有鱼邀请方出站队列已满')
        packet=protocol.notification(protocol.RESULT,inv.opaque,lease.actor,inv.skill,value['result'])
        frame=self._frame(inviter,a,'result',lease,b.key(lease),packet,invitation=inv,result=value['result'])
        self.pending.setdefault(inviter.token,[]).append(frame)
        # 拒绝也需等待原结果真正交付，避免重复答复排队；不把opaque当授权。
        self.approvals[inv.token]=Approval(_SEAL,inv)if value['result']==0 else None
        return inv

    def approval(self,lease,target,*,skill=JOIN):
        with self.registry.lock:
            self.registry._peer(lease,owner=True);self._prune()
            for token,approval in self.approvals.items():
                if(approval is not None and approval.invite.inviter is lease
                   and approval.invite.target.actor==target and approval.invite.skill==skill and token in self.resumed):
                    self._valid(approval.invite);return approval
            raise TeamRejected('双人动作施放没有已交付的双方同意凭据')

    def validate_approval(self,lease,approval):
        """双方各自owner可验证同一同意凭据；仅邀请方能最终consume。"""
        with self.registry.lock:
            self.registry._peer(lease,owner=True);self._prune()
            if type(approval)is not Approval or approval.seal is not _SEAL:
                raise TeamRejected('有鱼同意凭据类型不符')
            inv=approval.invite
            if(lease is not inv.inviter and lease is not inv.target
               or self.invites.get(inv.token)is not inv
               or self.approvals.get(inv.token)is not approval or inv.token not in self.resumed):
                raise TeamRejected('有鱼同意凭据不属于当前双方或已经失效')
            self._valid(inv)
            return True

    def consume(self,lease,approval):
        """双方状态事务成功后在同一Registry锁下调用；失败施放不得消费。"""
        return self.commit_approval(lease,approval,lambda:None)

    def commit_approval(self,lease,approval,commit):
        """原同意在源writer前线性化；writer失败不消耗，成功后不重判时钟。

        commit只由邀请方owner同步执行已有源writer，不写接收方Store。
        """
        with self.registry.lock:
            self.validate_approval(lease,approval)
            if approval.invite.inviter is not lease:raise TeamRejected('仅有鱼邀请方能提交施放')
            result=commit()
            token=approval.invite.token
            self.invites.pop(token);self.approvals.pop(token)
            self.invited.discard(token);self.resumed.discard(token)
            return result

    def commit_buffs(self,sides,*,speed_packets=()):
        """唯一writer成功后公布已提交Buff；不伪装成已交付客户端回执。"""
        from fashion_youyu_effects import _view_buffs
        for side in sides:
            snapshot=side.snapshot
            self.committed_buffs[snapshot.lease.token]=(snapshot.view_key,_view_buffs(side.state,snapshot.lease.actor))
        snapshots={side.snapshot.lease.actor:side.snapshot for side in sides}
        for packet in speed_packets:
            speed=decode_speed(packet);snapshot=snapshots[speed['actor']]
            self.committed_speed[snapshot.lease.token]=(snapshot.view_key,packet,tuple(speed[k]for k in SPEED_FIELDS))

    def note_root(self,recipient,packet,keys,buffs):
        """只由已提交Root的实际sendall成功路径调用，不跨线程发送。"""
        self.registry._peer(recipient,owner=True)
        if len(packet)<24:return
        mid=int.from_bytes(packet[4:8],'big');actor=int.from_bytes(packet[12:20],'big')
        key=keys.get(actor)
        if(actor==recipient.actor or key not in self.shown.get(recipient.token,{})
           or int.from_bytes(packet[20:24],'big')!=1):return
        delivered=self.shown_buffs.setdefault(recipient.token,{}).setdefault(key,{})
        if mid==0x161 and len(packet) in (49,53):
            bid=int.from_bytes(packet[24:28],'big');serial=int.from_bytes(packet[36:40],'big')
            row=buffs.get((actor,bid,serial))
            if row is not None and row.packet==bytes(packet):delivered[bid]=row
        elif mid==0x162 and len(packet)==32:
            serial=int.from_bytes(packet[24:28],'big');bid=int.from_bytes(packet[28:32],'big')
            old=delivered.get(bid)
            if old is not None and old.serial==serial:delivered.pop(bid)

    def send(self,lease,connection,frame):
        """发送前复查，只有sendall成功才记录入场/邀请回执；不跨线程发送。"""
        with self.registry.lock:
            peer=self.registry._peer(lease,owner=True)
            if connection is not peer.connection:raise TeamRejected('有鱼只能发送本owner的真实socket')
            if(type(frame)is not Frame or frame.seal is not _SEAL or frame.service is not self
               or frame.recipient is not lease):raise TeamRejected('有鱼出站帧归属不符')
            self._prune()
            try:own,wanted=self._wanted(lease)
            except TeamRejected:return False
            if frame.binding!=own.key(lease):return False
            if frame.kind in ('prop_stop', 'actor_cast'):
                queued = self.visual_cues.get(lease.token, [])
                if not any(cue is frame for cue in queued) or not self._visual_cue_current(lease, own, wanted, frame):
                    return False
                connection.sendall(transport(frame.packet))
                queued.remove(frame)
                return True
            shown=self.shown.setdefault(lease.token,{})
            if frame.kind=='leave':
                if frame.subject_key in wanted or frame.subject_key not in shown:return False
            elif frame.kind in('enter','move'):
                current=wanted.get(frame.subject_key)
                if current is None or current[1].pose()!=frame.pose:return False
                if frame.kind=='enter':
                    if any(subject.actor==frame.subject.actor for subject,_ in shown.values()):return False
                    if frame.packet!=current[1].enter:return False
                else:
                    prior=shown.get(frame.subject_key)
                    if prior is None or (frame.move_mode,frame.packet)!=self._move(*current,prior[1]):
                        return False
            elif frame.kind=='social':
                current=wanted.get(frame.subject_key)
                if current is None or frame.subject_key not in shown:return False
                social=current[1].social
                if (social is None or frame.packet!=social.update(frame.subject.actor)
                        or self.shown_social.get(lease.token,{}).get(frame.subject_key)==social):return False
            elif frame.kind=='title':
                from title_actor_protocol import update
                current=wanted.get(frame.subject_key)
                if current is None or frame.subject_key not in shown:return False
                title_info=current[1].title_info
                if (title_info is None or frame.packet!=update(frame.subject.actor,title_info)
                        or self.shown_titles.get(lease.token,{}).get(frame.subject_key)==title_info):return False
            elif frame.kind=='idle_slots':
                current=wanted.get(frame.subject_key)
                if current is None or frame.subject_key not in shown:return False
                slots=current[1].idle_slots
                if (slots is None or frame.packet!=build_idle_sync(frame.subject.actor,slots)
                        or self.shown_idle.get(lease.token,{}).get(frame.subject_key)==slots):return False
            elif frame.kind in('buff_add','buff_remove','speed'):
                current=wanted.get(frame.subject_key)
                if frame.subject_key not in shown:return False
                if current is None and (frame.kind!='buff_remove' or frame.buff.id not in UNLINK_VIEWS):return False
                delivered=self.shown_buffs.setdefault(lease.token,{}).setdefault(frame.subject_key,{})
                if frame.kind=='speed':
                    view=current[1]
                    if(frame.speed_info!=view.speed_info or frame.packet!=view.speed_packet
                       or self.shown_speed.get(lease.token,{}).get(frame.subject_key)==view.speed_info):return False
                else:
                    desired=self._desired_buffs(lease,own,current[1],wanted,shown) if current is not None else {}
                    old=delivered.get(frame.buff.id)
                    if frame.kind=='buff_add':
                        if(desired.get(frame.buff.id)!=frame.buff or old is not None
                           or frame.packet!=_visible_add(frame.buff,frame.at)):return False
                    elif(old!=frame.buff or desired.get(frame.buff.id)==frame.buff
                         or frame.packet!=build_buff_remove(frame.subject.actor,frame.buff.id,frame.buff.serial)):return False
            else:
                queued=self.pending.get(lease.token,[])
                if not any(item is frame for item in queued):return False
                try:self._valid(frame.invitation)
                except TeamRejected:return False
            connection.sendall(transport(frame.packet))
            if frame.kind=='leave':
                shown.pop(frame.subject_key)
                self.shown_entries[lease.token].pop(frame.subject_key)
                self.shown_buffs.get(lease.token,{}).pop(frame.subject_key,None)
                self.shown_speed.get(lease.token,{}).pop(frame.subject_key,None)
                self.shown_social.get(lease.token,{}).pop(frame.subject_key,None)
                self.shown_idle.get(lease.token,{}).pop(frame.subject_key,None)
                self.shown_titles.get(lease.token,{}).pop(frame.subject_key,None)
            elif frame.kind in('enter','move'):
                shown[frame.subject_key]=(frame.subject,(*frame.pose,frame.move_mode))
                if frame.kind=='enter':
                    self.shown_entries.setdefault(lease.token,{})[frame.subject_key]=uuid.uuid4().hex
                    self.shown_buffs.setdefault(lease.token,{})[frame.subject_key]={}
                    self.shown_speed.setdefault(lease.token,{})[frame.subject_key]=current[1].speed_info
                    self.shown_social.setdefault(lease.token,{})[frame.subject_key]=current[1].social
                    self.shown_titles.setdefault(lease.token,{})[frame.subject_key]=current[1].title_info
            elif frame.kind=='buff_add':delivered[frame.buff.id]=frame.buff
            elif frame.kind=='buff_remove':delivered.pop(frame.buff.id)
            elif frame.kind=='speed':self.shown_speed.setdefault(lease.token,{})[frame.subject_key]=frame.speed_info
            elif frame.kind=='social':self.shown_social.setdefault(lease.token,{})[frame.subject_key]=social
            elif frame.kind=='title':self.shown_titles.setdefault(lease.token,{})[frame.subject_key]=title_info
            elif frame.kind=='idle_slots':self.shown_idle.setdefault(lease.token,{})[frame.subject_key]=slots
            else:
                self.pending[lease.token]=[item for item in self.pending[lease.token]if item is not frame]
                token=frame.invitation.token
                if frame.kind=='invited':self.invited.add(token)
                elif frame.result==0:self.resumed.add(token)
                else:
                    self.invites.pop(token);self.approvals.pop(token,None);self.invited.discard(token)
            return True
