"""已提交机关job对应的原施法身份；命中、落空和清理复用起手flow。"""
from skill_protocol import build_cast_visual_probe
from dataclasses import dataclass,field

@dataclass
class CastVisuals:
    opened:dict=field(default_factory=dict)

    def begin(self,runtime,job,skill,actor,*,routine,direction=0.):
        runtime.flow=(runtime.flow+1)&65535
        self.opened[job]=(skill,actor,runtime.flow,direction)
        return build_cast_visual_probe(skill,actor,runtime.flow,routine=routine,caster_direction=direction)

    def end(self,job,routine):
        if job not in self.opened:return []
        skill,actor,flow,direction=self.opened.pop(job)
        return [build_cast_visual_probe(skill,actor,flow,routine=routine,caster_direction=direction)]

    def clear(self,actors=None):
        packets=[]
        for job,(_,actor,_,_)in tuple(self.opened.items()):
            if actors is None or actor in actors:packets.extend(self.end(job,0x200))
        return packets
