"""Offline basic-attack driver window; no permanent or login Buff grant.

180108 is the original three-strike marker;181020 preCast condition sends
18101501/18102201 when it exists and181403 does not. Two seconds follows
the sampled181011 behavior's DEFAULT duration, an explicit offline policy.
Full official combo state, cooldown and hit results are not reconstructed.
"""
from native_buff_protocol import build_buff_add,build_buff_remove
SOURCE_BEFORE_SHA256='d6f9670eabc4fa97862f9710a0a3e17f7a8c205b4ee5c71238e99001f2d5a536'

SCRIPT_CASTS=(18101501,18102201)
MARKER=180108
INSTANCE=0x53570001
INTERRUPT_INSTANCE=0x53570002
WINDOW_MS=2000
DRIVER_POSTPONE_MS=600

def build_driver_visuals(actor,flow,direction,*,movement=None):
    from skill_protocol import build_cast_visual_probe
    from skill_direction_protocol import with_cooperator_direction
    from native_puppet_protocol import build_puppet_turn
    from native_zhenwu_shadow import shadow_actor_id
    from skill_cast_routines import START,DEFAULT
    from skill_phase_policy import POSTPONE_OPEN_ROUTINE
    # The authored181015 CHANT has puppet animation6065; its castType2
    # length is600ms.181022 DEFAULT has owner animation6135. The script's
    # additional literal20 has no proven unit; do not claim20ms emulation.
    initial=[build_cast_visual_probe(18101501,actor,flow,routine=POSTPONE_OPEN_ROUTINE,caster_direction=direction),
             build_cast_visual_probe(18102201,actor,flow,routine=START|DEFAULT,caster_direction=direction)]
    tail=[build_cast_visual_probe(18101501,actor,flow,routine=DEFAULT,caster_direction=direction)]
    # Native index0 aligns the owner only. Explicitly align the bound shadow
    # (index1) and its behavior vector too, preserving the same radians.
    turn=build_puppet_turn(shadow_actor_id(actor),direction)
    initial=[with_cooperator_direction(p,direction) for p in initial]
    if movement is not None:
        from native_skill_motion import apply_rush_path
        initial,_=apply_rush_path(initial,18102201,direction,movement)
    return ([turn,*initial], [turn,*[with_cooperator_direction(p,direction) for p in tail]])

class ZhenwuWindow:
    def __init__(self,actor,clock):
        self.actor=actor;self.clock=clock;self.until=0;self.marker_active=False;self.interrupt_until=0;self.driver_tail=None
    def schedule_driver_tail(self,packets,*,at=None):
        self.driver_tail=((self.clock() if at is None else at)+DRIVER_POSTPONE_MS/1000,packets)
    def permits(self,spell,*,at=None):return spell not in (*SCRIPT_CASTS,18102001) or (self.clock() if at is None else at)<self.until
    def clear_window(self):
        active=self.marker_active;self.marker_active=False;self.until=0
        return [build_buff_remove(self.actor,MARKER,INSTANCE)] if active else []
    def on_cast(self,spell,*,at=None):
        if spell==18101001:
            self.until=(self.clock() if at is None else at)+WINDOW_MS/1000
            self.marker_active=True
            return [build_buff_add(self.actor,MARKER,self.actor,INSTANCE,WINDOW_MS)]
        if spell==18102001:
            packets=self.clear_window()
            self.interrupt_until=(self.clock() if at is None else at)+1
            return packets+[build_buff_add(self.actor,180103,self.actor,INTERRUPT_INSTANCE,1000)]
        if spell==18102201 or spell not in (18101501,18102001):
            return self.clear_window()
        return []
    def poll(self,*,at=None):
        now=self.clock() if at is None else at
        packets=[]
        if self.driver_tail and now>=self.driver_tail[0]:
            packets+=self.driver_tail[1];self.driver_tail=None
        if self.marker_active and now>=self.until:packets+=self.clear_window()
        if self.interrupt_until and now>=self.interrupt_until:
            self.interrupt_until=0
            packets.append(build_buff_remove(self.actor,180103,INTERRUPT_INSTANCE))
        return packets
