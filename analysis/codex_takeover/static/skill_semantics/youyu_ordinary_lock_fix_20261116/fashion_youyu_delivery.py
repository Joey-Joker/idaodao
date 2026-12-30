"""有鱼已提交动作的本连接发送回执；不读另一owner的活Entry。

每个接收者先完成自己的原效果/START批次，再交付唯一DEFAULT。
已失效或已交付的封装仍由本层消费，不能退回普通socket发送。
"""
from dataclasses import dataclass,field
from fashion_youyu_effects import _profile_hash
from native_raid_team import TeamRejected
from native_local_server import wire

_SEAL=object()


class Packet(bytes):
    def __new__(cls,raw,ticket):
        value=super().__new__(cls,raw);value.ticket=ticket
        return value


@dataclass
class Publication:
    token:str
    source:object
    scopes:dict
    keys:dict
    ack:bytes
    default:bytes
    buffs:dict
    active:bool=True
    bindings:dict=field(default_factory=dict)
    roots:dict=field(default_factory=dict)
    sent:dict=field(default_factory=dict)
    phase:dict=field(default_factory=dict)
    phase_until:float=0.
    closed:set=field(default_factory=set)


@dataclass(frozen=True)
class Ticket:
    seal:object
    publication:Publication
    recipient:object
    binding:tuple
    kind:str
    index:int
    raw:bytes


class Delivery:
    def __init__(self,peers):
        self.peers=peers;self.registry=peers.registry;self.publications={}

    def begin(self,token,effects,ack,default,*,speed_packets=()):
        from fashion_youyu_effects import _view_buffs
        snapshots=[side.snapshot for side in effects.sides]
        publication=Publication(token,effects.source.lease,
            {s.lease.token:s.context['scope']for s in snapshots},
            {s.lease.token:s.view_key for s in snapshots},ack,default,
            {(side.snapshot.lease.actor,row.id,row.serial):row for side in effects.sides
                for row in _view_buffs(side.state,side.snapshot.lease.actor)if row.packet is not None})
        self.peers.commit_buffs(effects.sides,speed_packets=speed_packets)
        self.publications[token]=publication
        return publication

    def _binding(self,owner):
        e=owner.entry
        return(id(e),e.scope,e.generation,e.cancellation_serial,_profile_hash(e.profile))

    def root(self,publication,owner,packets):
        lease=owner.tx.lease;token=lease.token
        if token not in publication.scopes or token in publication.roots:
            raise ValueError('Youyu root delivery already installed or wrong participant')
        binding=self._binding(owner);publication.bindings[token]=binding
        result=tuple(Packet(raw,Ticket(_SEAL,publication,lease,binding,'root',i,raw))for i,raw in enumerate(packets))
        publication.roots[token]=result;publication.sent[token]=0
        return result

    def retire(self,publication):
        publication.active=False
        self._prune(publication)

    def _prune(self,publication):
        if publication.source.token not in self.registry.peers:publication.active=False
        if publication.active:return
        if all(token in publication.closed or token not in self.registry.peers
            or token in publication.roots and publication.sent[token]==len(publication.roots[token])
            for token in publication.scopes):self.publications.pop(publication.token,None)

    def blocked(self,owner):
        return self.blocked_lease(owner.tx.lease)

    def blocked_lease(self,lease):
        token=lease.token
        return any(token not in p.closed and token in p.roots and p.sent[token]<len(p.roots[token])
            for p in self.publications.values())

    def source_current(self,publication,owner):
        if not publication.active:return False
        if(owner.tx.lease is not publication.source
           or self._binding(owner)!=publication.bindings.get(publication.source.token)):
            self.retire(publication);return False
        try:available=owner._host_current(publication.scopes[publication.source.token])
        except ValueError:available=False
        if not available:self.retire(publication)
        return available

    def phase(self,publication,owner,packet,issued):
        if not self.source_current(publication,owner):return
        if packet!=publication.default or publication.phase:return
        publication.phase_until=issued['expires']
        # 接收方可能尚未消费committed outcome；它在自己的root安装后封装。
        publication.phase={token:None for token in publication.scopes}

    def poll(self,owner):
        lease=owner.tx.lease;result=[]
        for publication in tuple(self.publications.values()):
            self._prune(publication)
            token=lease.token
            if token in publication.closed:continue
            if token in publication.roots:
                result.extend(publication.roots[token][publication.sent[token]:])
            if not publication.active:
                self._prune(publication)
                continue
            if token not in publication.phase or token not in publication.bindings:continue
            if self.registry.clock()>publication.phase_until:
                self.retire(publication);continue
            if publication.sent[token]!=len(publication.roots[token]):continue
            packet=publication.phase[token]
            if packet is False:continue
            if packet is None:
                raw=publication.default
                packet=Packet(raw,Ticket(_SEAL,publication,lease,publication.bindings[token],'default',0,raw))
                publication.phase[token]=packet
            result.append(packet)
        return result

    def _committed_view(self,publication,lease):
        peer=self.registry._peer(lease);current=self.peers.views.get(lease.token)
        if current is None:raise TeamRejected('Youyu committed peer view withdrawn')
        view,at=current
        if(not peer.ready or view.scope!=(lease.actor,peer.member['map_id'],peer.scene,peer.member.get('instance',0))
           or view.scope!=publication.scopes[lease.token]or view.key(lease)!=publication.keys[lease.token]):
            raise TeamRejected('Youyu committed peer changed role or scene')
        return view

    def send(self,owner,connection,packet):
        if type(packet)is not Packet:return False
        with self.registry.lock:
            lease=owner.tx.lease;peer=self.registry._peer(lease,owner=True);ticket=packet.ticket
            if connection is not peer.connection:raise TeamRejected('Youyu delivery must use own actual socket')
            if(type(ticket)is not Ticket or ticket.seal is not _SEAL or ticket.recipient is not lease
               or bytes(packet)!=ticket.raw):raise ValueError('Youyu delivery packet binding mismatch')
            publication=ticket.publication;token=lease.token
            if(self.publications.get(publication.token)is not publication or token in publication.closed):return True
            if ticket.kind!='root'and not publication.active:return True
            if self._binding(owner)!=ticket.binding:return True
            try:
                if ticket.kind=='root':
                    if not owner._host_identity(publication.scopes[token]):return True
                    own=self._committed_view(publication,lease)
                else:
                    if not owner._host_current(publication.scopes[token]):return True
                    source=self.peers._view(publication.source);own,wanted=self.peers._wanted(lease)
            except ValueError:return True
            if own.key(lease)!=publication.keys[token]:return True
            if ticket.kind!='root'and(source.key(publication.source)!=publication.keys[publication.source.token]
               or not source.alive or not own.alive):return True
            if ticket.kind!='root'and lease is not publication.source:
                key=source.key(publication.source)
                if(key not in self.peers.shown.get(token,{})
                   or ticket.kind!='root'and key not in wanted):return True
            if ticket.kind=='root':
                packets=publication.roots[token]
                if ticket.index!=publication.sent[token]or packets[ticket.index]is not packet:return True
                if ticket.raw==publication.ack:
                    if not publication.active:
                        publication.sent[token]+=1;self._prune(publication)
                        return True
                    try:
                        source=self._committed_view(publication,publication.source)
                    except ValueError:
                        publication.sent[token]+=1;self._prune(publication)
                        return True
                    if lease is not publication.source and source.key(publication.source)not in self.peers.shown.get(token,{}):
                        publication.sent[token]+=1;self._prune(publication)
                        return True
            elif ticket.kind=='default':
                if(publication.phase.get(token)is not packet or self.registry.clock()>publication.phase_until
                   or publication.sent[token]!=len(publication.roots[token])):return True
            else:raise ValueError('Youyu delivery phase kind changed')
            connection.sendall(wire(packet))
            if ticket.kind=='root':
                keys={scope[0]:publication.keys[lease]for lease,scope in publication.scopes.items()}
                self.peers.note_root(lease,bytes(packet),keys,publication.buffs)
            if ticket.kind=='root':publication.sent[token]+=1
            else:publication.phase[token]=False
            self._prune(publication)
            return True

    def close(self,owner):
        lease=owner.tx.lease
        for publication in tuple(self.publications.values()):
            if lease.token in publication.scopes:publication.closed.add(lease.token)
            if lease is publication.source:self.retire(publication)
            elif lease.token in publication.scopes:
                publication.phase.pop(lease.token,None)
            self._prune(publication)
