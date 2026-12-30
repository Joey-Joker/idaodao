"""有鱼199/200的源施放与组状态；原生FollowLink同步尚未接入。

双方屏障完成后安装原Entry阶段。公共零费用不写Store，私有实例沿既有
cost receipt提交一次；DEFAULT只消费已签发阶段，不重跑QS或再次付款。
"""
import copy,hashlib,math
from collections import deque
from dataclasses import replace
from fashion_youyu_effects import JOIN,LEAVE,SOLO,material,capture,quote
from fashion_youyu_peers import Packet as PeerPacket,View
from native_raid_team import TeamRejected
import fashion_youyu_protocol as duet_wire
from fashion_youyu_protocol import cast as encode_cast
from fashion_youyu_transaction import Transactions
from native_career_image_transfer import blocked as image_blocked
from native_entry_skills import FALLBACK_HOLD
from native_skill_cooldowns import binding as cd_binding,build_skill_cooldown
from skill_protocol import decode_cast_request
from skill_support import build_cast_failure
from world_mob_combat import request_target
from fashion_youyu_delivery import Delivery


def _host_active(host,scope):
    from fashion_private_scene import contains
    return host.active()or contains(host,scope)


class Casts:
    def __init__(self,peers):
        self.transactions=Transactions(peers);self.frames={};self.delivery=Delivery(peers);self.snapshots={}

    def owner(self,lease,entry,context,*,host):
        from native_gameplay import Skills
        if type(host.c.active[0])is not Skills:raise ValueError('Youyu cast requires actual Skills lifecycle owner')
        return Owner(self,lease,entry,context,host)

    def bind_session(self,c):
        """Use the existing ready role, RaidTeam lease and original snapshot owner."""
        from native_raid_team import RaidTeam
        current=c.fashion_youyu
        with self.transactions.registry.lock:
            host=None
            if(c.connection is not None and c.role is not None and c.scene_ready
               and len(c.active)>=3 and type(c.team)is RaidTeam):
                if c.team.registry is not self.transactions.registry:
                    raise ValueError('Youyu session and RaidTeam registries differ')
                scope=(c.role['actor_id'],c.npcs.map_id,c.npcs.scene,c.instance_id)
                if c.dungeon is not None and _host_active(c.dungeon,scope):host=c.dungeon
                elif c.world_mobs is not None and c.world_mobs.active():host=c.world_mobs
            if host is None:
                if current is not None:c._close_youyu('session_unavailable')
                return None
            entry=c.active[0].entry_skills
            scope=(entry.actor,c.npcs.map_id,c.npcs.scene,c.instance_id)
            if current is not None:
                if current.manager is not self:raise ValueError('Youyu session manager changed')
                if(current.entry is entry and current.host is host and current.tx.lease is c.team.lease
                   and current.session_scope==scope and not current.closed):return current
                c._close_youyu('session_replaced')
            c.team._publish()
            if host is c.world_mobs:
                from native_entry_world import snapshot
            else:
                from native_entry_runtime import _snapshot as snapshot
            owner=self.owner(c.team.lease,entry,
                lambda:snapshot(host,dict(spell=SOLO,flow=0,target=0,observe_only=True)),host=host)
            owner.session_scope=scope;c.fashion_youyu=owner
            entry.emit('fashion_youyu_session_bound',actor=entry.actor,scope=scope)
            return owner


class Owner:
    def __init__(self,manager,lease,entry,context,host):
        self.manager=manager;self.entry=entry;self.host=host;self.root=None;self.current=None;self.publication=None
        self.tx=manager.transactions.owner(lease,entry,context,commit=self._charge,speed_owner=host)
        self._reply_iterator=None;self._reply_packets=deque();self._reply_call=False;self._known_phases=deque(maxlen=256)
        self.closed=False
        self._deferred_cast=None;self._deferred_until=None;self._deferred_approval=None
        self.peer_publication_error=None
        self._cleanup=None

    @property
    def blocked(self):
        with self.tx.manager.registry.lock:
            return self.tx.blocked or self.manager.delivery.blocked(self)

    def run_gameplay(self,callback,*args,**kwargs):
        with self.tx.manager.registry.lock:
            if self.manager.delivery.blocked(self):raise ValueError('Youyu committed feedback pending')
            try:return self.tx.run_gameplay(callback,*args,**kwargs)
            finally:self._refresh_delivery()

    def run_steps(self,iterator):
        """逐next加gate；暂停时保留传入iterator，调用方下一轮复用它。"""
        while True:
            with self.tx.manager.registry.lock:
                if self.blocked:return
                try:packet=self.run_gameplay(next,iterator)
                except StopIteration:return
            yield packet

    def _refresh_delivery(self):
        if self.publication is not None:
            self.manager.delivery.source_current(self.publication,self)

    def delivery_replies(self):
        with self.tx.manager.registry.lock:
            self.tx._own();self._refresh_delivery()
            return self.manager.delivery.poll(self)

    def send_owned_response(self,connection,packet):
        from fashion_youyu_group_cleanup import Packet as CleanupPacket
        if type(packet)is CleanupPacket:
            from fashion_youyu_effects import _profile_hash
            from native_local_server import wire
            if packet.owner is not self or self.closed:return True
            with self.tx.manager.registry.lock:
                peer=self.tx._own();e=self.entry
                if connection is not peer.connection:raise ValueError('Youyu cleanup response connection changed')
                row=self.tx.manager.groups.retirements.get(packet.group)
                if(packet.sent or row is None or row.group.version!=packet.version
                   or self.tx.lease.token not in row.remaining
                   or packet.binding!=(id(e),e.scope,e.generation,e.cancellation_serial,_profile_hash(e.profile))
                   or not self._reply_packets or self._reply_packets[0]is not packet):return True
                connection.sendall(wire(packet));packet.sent=True
                return True
        if type(packet)is PeerPacket:
            self.tx.manager.peers.send(self.tx.lease,connection,packet.frame)
            return True
        return self.manager.delivery.send(self,connection,packet)

    def _reply_busy(self):
        tokens=self.tx.manager.reply_busy;token=self.tx.lease.token
        if not self.closed and(self._reply_iterator is not None or self._reply_packets or self._reply_call):tokens.add(token)
        else:tokens.discard(token)

    @property
    def can_dispatch(self):
        return(not self.closed and not self.blocked and self._deferred_cast is None
            and self._reply_iterator is None and not self._reply_packets)

    def dispatch(self,callback,*args):
        with self.tx.manager.registry.lock:
            self.tx._own()
            if not self.can_dispatch:raise ValueError('Youyu ordinary reply batch still pending')
            self._reply_call=True;self._reply_busy()
            try:
                packets=self.run_gameplay(callback,*args)
                if not self.closed:self._reply_packets.extend(packets or())
                return packets
            finally:self._reply_call=False;self._reply_busy()

    def ordinary_replies(self,factory):
        while True:
            with self.tx.manager.registry.lock:
                self.tx._own()
                if self.closed or self.blocked or self._reply_packets:return
                if self._reply_iterator is None:self._reply_iterator=iter(factory());self._reply_busy()
                try:packet=self.run_gameplay(next,self._reply_iterator)
                except StopIteration:
                    self._reply_iterator=None;self._reply_busy();return
                if not self.closed:self._reply_packets.append(packet)
            yield packet

    def response_sent(self,connection,packet):
        with self.tx.manager.registry.lock:
            peer=self.tx._own()
            if connection is not peer.connection:raise ValueError('Youyu ordinary response connection changed')
            if self._reply_packets and self._reply_packets[0]is packet:
                self._reply_packets.popleft();self._reply_busy()
                if self._cleanup is not None and self._cleanup[1]is packet:
                    self.tx.manager.groups.cleaned(self.tx.lease,self._cleanup[0]);self._cleanup=None

    def cleanup_replies(self):
        from fashion_youyu_group_cleanup import quote,apply,Packet
        with self.tx.manager.registry.lock:
            if self._cleanup is not None:
                return [p for p in self._reply_packets if type(p)is Packet and not p.sent]
            groups=self.tx.manager.groups
            for group,reason,member in groups.cleanup(self.tx.lease):
                row=groups.retirements[group.token]
                publication=self.publication;pending=self.entry.pending
                keys={(self.entry.actor,b.id,b.serial)for b in member.buffs}
                if(self.can_dispatch and not self._reply_call and publication is not None
                   and publication.source is self.tx.lease and keys.intersection(publication.buffs)
                   and pending is not None and pending['plan']['spell']==JOIN
                   and pending['plan']['scope']==member.scope):
                    # Another recipient may already have retired/pruned this
                    # shared publication. Cancel only this source's old JOIN.
                    self.manager.delivery.retire(publication)
                    self.entry.cancel('youyu_group_retired');self.current=None;self.publication=None
                result=quote(self,group,reason,member,row.departed)
                if result.reason=='native_default_retirement_required':
                    for token in result.publications:
                        publication=self.manager.delivery.publications[token]
                        self.manager.delivery.retire(publication)
                        if self.publication is publication:
                            if(self.entry.pending and self.entry.pending['plan']['spell']==JOIN
                               and self.entry.pending['plan']['scope']==member.scope):
                                self.entry.cancel('youyu_group_retired')
                            self.current=None;self.publication=None
                    result=quote(self,group,reason,member,row.departed)
                if result.status in('stale','noop'):
                    groups.cleaned(self.tx.lease,group.token);continue
                if result.status!='ready':continue
                packets=[Packet(raw,self,group)for raw in result.draft.packets]
                result=apply(self,result.draft)
                if result.status!='applied':continue
                self._reply_packets.extend(packets);self._reply_busy()
                self._cleanup=(group.token,packets[-1])
                self.publish_current()
                return packets
            return []

    def publish(self,view,*,context=None):
        with self.tx.manager.registry.lock:
            self.tx._own()
            if self.blocked:raise ValueError('Youyu owner cannot publish tentative state')
            self.tx.manager.peers.publish(self.tx.lease,view)
            snapshot=capture(self.tx.manager.peers,self.tx.lease,self.entry,self.tx.context()if context is None else context)
            self.manager.snapshots[self.tx.lease.token]=snapshot
            return snapshot

    def publish_current(self):
        from native_career_speed_owner import _baseline,decode,encode,KEY,FIELDS
        from native_career_mechanic_state import profile_fingerprint
        from role_fashion_projection import project_role_fashion
        from fashion_youyu_effects import _view_buffs,permissions,_profile_hash
        with self.tx.manager.registry.lock:
            self.tx._own()
            if self.blocked:return False
            if self.host.store.state.powers[0][0]<=0:self.tx.manager.retire_group(self.tx.lease,'dead')
            try:context=self.tx.context()
            except (ValueError,OSError)as error:
                self.manager.snapshots.pop(self.tx.lease.token,None)
                self.tx.manager.peers.publish(self.tx.lease,None)
                if self.peer_publication_error!=str(error):
                    self.entry.emit('fashion_youyu_peer_sample_unavailable',actor=self.entry.actor,reason=str(error))
                self.peer_publication_error=str(error)
                return False
            direction=context.get('original_native_facing_radians')
            if type(direction)not in(int,float)or not math.isfinite(direction):
                self.manager.snapshots.pop(self.tx.lease.token,None)
                self.tx.manager.peers.publish(self.tx.lease,None)
                self.peer_publication_error='actual native facing unavailable'
                return False
            e=self.entry;h=self.host;scope=tuple(context['scope']);state=e.fresh_state(scope)
            buffs=_view_buffs(state,e.actor);groups=self.tx.manager.groups
            if groups.current(self.tx.lease)is not None and groups.changed(self.tx.lease,id(e),scope,_profile_hash(e.profile),buffs):
                self.tx.manager.retire_group(self.tx.lease,'owner_pose_changed')
            baseline=_baseline(h,e,scope);speed=decode(baseline);marker=state.get('status',{}).get(KEY)
            effective=(speed['walk'],speed['back'])
            if marker is not None:
                if(tuple(marker['scope'])!=scope or marker['baseline']!=baseline.hex()
                   or marker['profile']!=profile_fingerprint(e.profile)):
                    raise ValueError('Youyu publication speed projection retired')
                effective=tuple(marker['effective'])
            packet=encode(baseline,e.actor,*effective);speed=decode(packet)
            view=View.create(h.c.role,scope=scope,generation=id(e),physical=context['position'],
                position=context['wire_position'],direction=direction,speed_info=tuple(speed[k]for k in FIELDS),
                powers=context['powers'],equipment=project_role_fashion(h.store.state,now=h.store.wall_clock())['equipment'],
                learned=permissions(e,state),buffs=buffs,speed_packet=packet)
            self.publish(view,context=context);self.peer_publication_error=None
            return True

    def handle_request(self,mid,packet):
        with self.tx.manager.registry.lock:
            self.tx._own()
            if mid in duet_wire.REQUESTS:
                try:self.tx.manager.peers.request(self.tx.lease,mid,packet)
                except TeamRejected as error:
                    value=duet_wire.decode_request(mid,packet,self.entry.actor)
                    self.entry.last_result=dict(accepted=False,spell=value['skill'],reason=str(error))
                    return [duet_wire.notification(duet_wire.RESULT,value['opaque'],value['peer'],value['skill'],1)]
                return []
            if mid!=0x172:return None
            request=decode_cast_request(packet);sid=request['spell_id'];flow=request['request_flow']
            if sid not in(JOIN,LEAVE):return None
            if(sid,flow)in self.entry.seen or self.root is not None:return self.cast(packet,None)
            try:
                if(int.from_bytes(packet[16:24],'big')!=self.entry.actor or not math.isfinite(request['caster_direction'])):
                    raise ValueError('Youyu request actor/direction changed')
                if self._deferred_cast is not None:
                    return []if packet==self._deferred_cast else[build_cast_failure(sid,flow)]
                if self._waiting_for_replies(request):
                    approval=self.tx.manager.peers.approval(self.tx.lease,request_target(request))if sid==JOIN else None
                    self._deferred_cast=packet
                    self._deferred_until=approval.invite.expires if approval is not None else None
                    self._deferred_approval=approval
                    return []
                source=capture(self.tx.manager.peers,self.tx.lease,self.entry,self.tx.context())
                target=None
                if sid==JOIN:
                    actor=request_target(request);token=self.tx.manager.registry.actors.get(actor)
                    target=self.manager.snapshots.get(token)
                    if target is None:raise ValueError('Youyu target owner snapshot not published')
                effects=quote(source,target,skill=sid,entry=self.entry)
                effects=self.tx.manager.groups.exit_effects(effects,self.manager.snapshots)
                return self.cast(packet,effects)
            except (ValueError,OSError)as error:
                self.entry.last_result=dict(accepted=False,spell=sid,flow=flow,reason=str(error))
                return [build_cast_failure(sid,flow)]

    def _waiting_for_replies(self,request):
        registry=self.tx.manager.registry;tokens=[self.tx.lease.token]
        if request['spell_id']==JOIN:
            token=registry.actors.get(request_target(request))
            if token is not None:tokens.append(token)
        elif request['spell_id']==LEAVE:
            tokens.extend(lease.token for lease in self.tx.manager.groups.leave_participants(self.tx.lease)
                          if lease is not self.tx.lease)
        return any(token in self.tx.manager.reply_busy or token in self.tx.manager.reserved
            or self.manager.delivery.blocked_lease(registry.peers[token].lease)for token in tokens)

    def _resume_cast(self):
        if self._deferred_cast is None:return []
        request=decode_cast_request(self._deferred_cast)
        if self._deferred_until is not None and self.tx.manager.registry.clock()>=self._deferred_until:
            self._deferred_cast=None;self._deferred_until=None;self._deferred_approval=None
            self.entry.last_result=dict(accepted=False,spell=request['spell_id'],flow=request['request_flow'],reason='Youyu invitation expired while replies were pending')
            return [build_cast_failure(request['spell_id'],request['request_flow'])]
        if self._waiting_for_replies(request):return []
        if self._deferred_approval is not None:
            try:self.tx.manager.peers.validate_approval(self.tx.lease,self._deferred_approval)
            except ValueError as error:
                self._deferred_cast=None;self._deferred_until=None;self._deferred_approval=None
                self.entry.last_result=dict(accepted=False,spell=request['spell_id'],flow=request['request_flow'],reason=str(error))
                return [build_cast_failure(request['spell_id'],request['request_flow'])]
        packet=self._deferred_cast;self._deferred_cast=None;self._deferred_until=None;self._deferred_approval=None
        return self.handle_request(0x172,packet)

    def accepted(self,packets):
        from fashion_youyu_delivery import Packet
        result=[]
        for packet in packets:
            if type(packet)is not Packet and packet in self._known_phases:self.accept(packet)
            else:result.append(packet)
        return result+self.delivery_replies()

    def network_replies(self):
        with self.tx.manager.registry.lock:
            self.tx._own();self.publish_current();outcome=self.poll();packets=list(outcome.packets)if outcome is not None else[]
            packets.extend(self.cleanup_replies())
            packets.extend(self._resume_cast())
            seen={id(packet)for packet in packets}
            packets.extend(packet for packet in self.delivery_replies()if id(packet)not in seen)
            packets.extend(PeerPacket(frame)for frame in self.tx.manager.peers.poll(self.tx.lease))
            return packets

    def _host_identity(self,scope):
        h=self.host;e=self.entry
        from fashion_private_scene import contains
        scene=h.c.npcs.scene if contains(h,scope)else h.scene
        return(not self.closed and _host_active(h,scope)and h.c.active[0].entry_skills is e and h.c.profile is e.profile
            and h.mall.actor==e.actor and h.c.role['actor_id']==e.actor
            and h.c.connection is self.tx.manager.registry._peer(self.tx.lease).connection
            and(h.c.npcs.map_id,scene)==(scope[1],scope[2]))

    def _host_current(self,scope):
        return self._host_identity(scope)and tuple(self.tx.context()['scope'])==scope

    def _ready(self,root):
        e=self.entry;h=self.host;p=root['plan'];key=root['cd']['cd_id']
        if self.manager.delivery.blocked(self):raise ValueError('Youyu committed feedback pending')
        if (image_blocked(e)or e.pending is not root['pending']or e.pending!=root['pending_value']
            or e.issued is not root['issued']or e.issued!=root['issued_value']
            or e.seen!=root['seen']):raise ValueError('Youyu previous action changed')
        if not self._host_current(p['scope']):
            raise ValueError('Youyu source owner retired')
        if e.clock()<h.cooldowns.get(key,0):raise ValueError('cooldown')
        if e.pending and e.pending['plan']['spell']==p['spell']and e.clock()<e.pending['next_at']:
            raise ValueError('offline_action_hold')

    def cast(self,packet,effects):
        with self.tx.manager.registry.lock:
            self.tx._own()
            req=decode_cast_request(packet);sid=req['spell_id'];flow=req['request_flow'];e=self.entry
            if(type(packet)is not bytes or int.from_bytes(packet[16:24],'big')!=e.actor
               or sid not in(JOIN,LEAVE)or not math.isfinite(req['caster_direction'])):
                raise ValueError('Youyu typed request owner/root/direction mismatch')
            # 只在完整请求及owner校验后沿Entry原seen去重。
            if(sid,flow)in e.seen:return []
            if self.root is not None:
                return []if packet==self.root['request']else[build_cast_failure(sid,flow)]
            try:
                if effects.skill!=sid or effects.source.lease is not self.tx.lease:
                    raise ValueError('Youyu request/effects source mismatch')
                target=None if sid==LEAVE else request_target(req)
                if sid==JOIN and(effects.target is None or effects.target.lease.actor!=target):
                    raise ValueError('Youyu request/effects target mismatch')
                if any(self.manager.delivery.blocked_lease(side.snapshot.lease)for side in effects.sides):
                    raise ValueError('Youyu participant committed feedback pending')
                row=copy.deepcopy(material()['raw_skills'][str(sid)]);cd=cd_binding(sid)
                if(row['costMP']!=0 or not row['functions']['CostExtraFunc']['null']
                   or row['subSkills']['values']or cd['cd_id']!=sid or cd['native_cd_ms']!=3000):
                    raise ValueError('Youyu original instant root cost/CD contract changed')
                direction=req['caster_direction']
                ack=encode_cast(sid,e.actor,target,flow,routine=1,direction=direction)
                default=encode_cast(sid,e.actor,target,flow,routine=0x101,direction=direction)
                stage=dict(skill=sid,row=row,behavior=row['behaviorID'],hold=FALLBACK_HOLD,
                    delay=0,open_routine=0x101,default_routine=0x101,strike_type=0,open=default,default=default)
                plan=dict(spell=sid,flow=flow,sequence_id=req['sequence_id'],direction=direction,
                    scope=tuple(effects.source.context['scope']),generation=e.generation+1,
                    state=None,packets=[],ack=ack,stages=[stage],mode='youyu-source',
                    costs={},expected_powers=copy.deepcopy(effects.source.context['powers']),
                    literal_book_anchor=sid,common_motion_operations=[])
                root=dict(plan=plan,cd=cd,request=packet,pending=e.pending,pending_value=copy.deepcopy(e.pending),
                    issued=e.issued,issued_value=copy.deepcopy(e.issued),seen=copy.deepcopy(e.seen),
                    effects=effects,reply=[build_skill_cooldown(cd)])
                self._ready(root)
                self.root=root
                token=self.tx.start(effects)
                self.manager.frames[token]=dict(ack=ack,remaining={s.snapshot.lease.token for s in effects.sides})
                return []
            except (ValueError,OSError)as error:
                self.root=None;e.last_result=dict(accepted=False,spell=sid,flow=flow,reason=str(error))
                return [build_cast_failure(sid,flow)]

    def _charge(self,effects):
        root=self.root
        if root is None or effects is not root['effects']:raise ValueError('Youyu source cast missing')
        self._ready(root);p=root['plan'];h=self.host;scope=p['scope'];accepted_at=self.entry.clock()
        prefix=hashlib.sha256(repr((scope,p['spell'],p['flow'],p['generation'])).encode()).hexdigest()
        if scope[3]:
            context=h.store.state.travel.get('instance')
            if(context is None or context['id']!=scope[3]or context['map_id']!=scope[1]
               or context['phase']not in('active','complete')):raise ValueError('Youyu private instance retired')
            receipt='entry:'+prefix+':cost'
            if receipt in context['casts']:raise ValueError('entry_cost_receipt_duplicate')
            draft=copy.deepcopy(h.store.state)
            draft.travel['instance']['casts']=(context['casts']+[receipt])[-256:]
            h._commit(draft)
        elif h.store.state.travel.get('instance')is not None:raise ValueError('Youyu public/private context mismatch')
        # 接受点与原authority一致；成功I/O后不再按过期位置重判。
        h.cooldowns[root['cd']['cd_id']]=(accepted_at if scope[3]else self.entry.clock())+3000/1000
        root['binding']=dict(charged=True,entry_controller=id(self.entry),entry_generation=p['generation'],
            entry_scope=scope,entry_prefix=prefix)

    def _release(self,token):
        frame=self.manager.frames[token];frame['remaining'].discard(self.tx.lease.token)
        frame['remaining'].intersection_update(self.tx.manager.registry.peers)
        if not frame['remaining']:self.manager.frames.pop(token)
        return frame

    def poll(self):
        with self.tx.manager.registry.lock:
            result=self.tx.poll()
            if result is None or result.status=='pending':return result
            frame=self._release(result.token)
            if result.status=='aborted':
                if self.root is not None:
                    p=self.root['plan'];self.entry.last_result=dict(accepted=False,spell=p['spell'],flow=p['flow'],reason=result.error)
                    self.root=None
                    return replace(result,packets=(build_cast_failure(p['spell'],p['flow']),))
                return result
            if self.root is None:
                e=self.entry
                if(e.pending and e.pending['plan']['spell']==SOLO
                   and '401273'not in e.state.get('buffs',{}).get(str(e.actor),{})):
                    # 对方已从单人姿态转入双人姿态，旧198阶段不得随后重新播出。
                    e.cancel('new_entry')
                packets=self.manager.delivery.root(frame['publication'],self,(*result.packets,frame['ack']))
                return replace(result,packets=packets)
            root=self.root;p=root['plan']
            # 屏障已合入本方速度；不能用原Effects覆盖最终state。
            p['state']=self.entry.state;p['packets']=list(result.packets)
            packets=self.entry.install_entry(p,root['binding'],root['reply'])
            packets=self.host.c.active[0].finish_entry(p['spell'],p['flow'],packets)
            if self.publication is not None:self.manager.delivery.retire(self.publication)
            self.publication=self.manager.delivery.begin(result.token,root['effects'],p['ack'],p['stages'][0]['default'],speed_packets=result.speeds)
            frame['publication']=self.publication
            packets=self.manager.delivery.root(self.publication,self,packets)
            self.current=(p['scope'],p['generation'],p['ack'],p['stages'][0]['default'])
            self._known_phases.extend((p['ack'],p['stages'][0]['default']))
            self.root=None
            return replace(result,packets=tuple(packets))

    def accept(self,packet):
        with self.tx.manager.registry.lock:
            self.tx._own();e=self.entry
            if self.blocked or self.current is None:return False
            scope,generation,ack,default=self.current
            try:available=self._host_current(scope)
            except ValueError:
                self.current=None
                return False
            if not available:
                self.current=None
                return False
            if e.scope!=scope or e.generation!=generation or packet not in(ack,default):return False
            phase=e.authorize(packet)
            if phase is None or phase.get('done'):return False
            phase['done']=True
            if packet==default:self.manager.delivery.phase(self.publication,self,packet,phase)
            return True

    def close(self,reason='Youyu source owner disconnected'):
        with self.tx.manager.registry.lock:
            self.closed=True
            self._deferred_cast=None;self._deferred_until=None;self._deferred_approval=None
            job=self.tx.active or self.tx.manager.reserved.get(self.tx.lease.token)
            self.tx.close(reason)
            if job is not None:self._release(job.token)
            self.manager.delivery.close(self)
            self.manager.snapshots.pop(self.tx.lease.token,None)
            self.tx.manager.peers.publish(self.tx.lease,None)
            self._reply_iterator=None;self._reply_packets.clear();self._reply_call=False;self._reply_busy()
            self.publication=None
            self._cleanup=None
            self.root=None;self.current=None
