"""Original event37/type26 codec,qualified to ONE actual owned image RID.

The generic dungeon helper intentionally restricts itself to player/NPC IDs.
No shared guard is relaxed here. Encode its original ordinary subject first,
then substitute only the newly appended u64 target-array slot; event indices,
lengths,damage payloads and native decoration bytes remain unchanged.
"""
from native_dungeon_damage import damage_row
import struct
from native_dungeon_packets import append_damage_feedback,_cast_layout
from native_item_effects import build_power_sync

def _owned(selection):
 from native_career_image_damage import validate
 validate(selection)
 if selection.actor>>48!=0x1f or selection.actor in(selection.attacker,selection.target.actor):raise ValueError('Actual distinct owned ET_PUPPET mirror required')
 return selection
def hp(selection,pair):
 p=_owned(selection)
 if type(pair)not in(list,tuple)or len(pair)!=2 or any(type(x)is not int for x in pair)or not 0<=pair[0]<=pair[1]<=0x7fffffff:raise ValueError('Actual mirror HP pair required')
 # Original build_power_sync/396BE40 uses a fullu64 RID. Consumer1D166A8
 # applies1D06890 to the already-resolved common actor's HP component. The
 # branch reads root+9 (the original sync reason byte),not an actor-kind enum;
 # this encoder's explicit reason0 does not take its0x11/0x0A skip branch.
 return build_power_sync(p.actor,{0:tuple(pair)},0)
def damage(selection,visual,plan,*,skill,caster,flow):
 p=_owned(selection);original_targets,_,_,_=_cast_layout(visual)
 if p.target.actor in original_targets:raise ValueError('Image feedback cannot retarget a pre-existing subject event array')
 amount=plan.get('damage')
 if type(amount)is not int or amount<=0:return visual
 result=append_damage_feedback(visual,[damage_row(p.target.actor,plan)],skill_id=skill,caster=caster,request_flow=flow)
 targets,_,_,tags=_cast_layout(result)
 if targets[-1]!=p.target.actor or len(targets)!=len(original_targets)+1 or tags.count(37)!=1:raise ValueError('Original single newly appended image feedback slot required')
 offset=33+8*(len(targets)-1)
 if int.from_bytes(result[offset:offset+8],'big')!=p.target.actor:raise ValueError('Original subject target slot changed')
 out=result[:offset]+struct.pack('>Q',p.actor)+result[offset+8:]
 # Exact substitution inverse must recover the original fully validated codec.
 if out[:offset]+struct.pack('>Q',p.target.actor)+out[offset+8:]!=result:raise ValueError('Original image target substitution changed unrelated native bytes')
 return out
