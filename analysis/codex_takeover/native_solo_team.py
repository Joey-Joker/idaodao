"""Owned, per-connection one-character team. No invites, fake members or loot."""
import hashlib,time
from static.dungeons import team_protocol as wire

class SoloTeam:
    def __init__(self,role,nonce,member,emit,clock=time.time):
        self.actor=role['actor_id'];self.nonce=nonce;self.member=member;self.emit=emit;self.clock=clock
        self.team_id=0;self.team_type=1;self.entered=0
    def initial(self):
        return [wire.info(self.team_id,self.team_type,self.member(),entered=self.entered)] if self.team_id else []
    def detach(self):
        if not self.team_id:return []
        packet=wire.dismissed(self.team_id);self.team_id=0
        return [packet]
    def tongxin_partner_distance(self):return None
    def has_friend_in_team(self):return False
    def handle_request(self,mid,inner):
        if mid not in (0x23bd,0x23ab,0x235f,0x2329,0x2338):return None
        if len(inner)>=24 and int.from_bytes(inner[16:24],'big')==10:return []
        value=wire.decode_request(mid,inner,self.actor)
        if mid==0x23ab:return self.initial()
        if mid==0x23bd:
            if value not in (0,1):return [wire.create_result(-1,value)]
            if not self.team_id:
                # Local identity namespace, as with reconstructed service NPCs.
                self.team_id=(3<<48)|int.from_bytes(hashlib.sha256((self.nonce+':solo-team:'+str(self.actor)).encode()).digest()[:6],'big')
                self.entered=int(self.clock());self.team_type=1
                self.emit('solo_team_created',actor=self.actor,team_id=self.team_id,members=1,leader=self.actor)
            return [*self.initial(),wire.create_result(0,value)]
        if mid==0x235f:
            if not self.team_id or value not in (1,2):return [wire.change_result(value,-1)]
            self.team_type=value
            self.emit('solo_team_type_changed',actor=self.actor,team_id=self.team_id,team_type=value,members=1)
            return [wire.change_result(value),*self.initial()]
        if not self.team_id or value!=self.team_id:
            return [wire.dismiss_result(-1)] if mid==0x2329 else [wire.leave_result(value,-1)]
        old=self.team_id;self.team_id=0
        self.emit('solo_team_closed',actor=self.actor,team_id=old,members=0)
        return [wire.dismiss_result() if mid==0x2329 else wire.leave_result(old),wire.dismissed(old)]
