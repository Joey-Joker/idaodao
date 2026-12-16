"""Explicit native postponed-cast phases with independently checked movement."""
# FullSkill CT_POSTPONE and native CHANT animation verified in the 114-skill
# scan. Five entries have no movement in either phase. Wudu17105001 has its
# separately audited DEFAULT630 path. CT_POSTPONE uses the alternate CHANT
# bit:371866d rejects normal CHANT (descriptor2), but accepts alternate
# CHANT (descriptor0x800). Both select the authored usage2 animation.
from skill_cast_routines import START,CHANT_ALTERNATE
POSTPONE_OPEN_ROUTINE=START|CHANT_ALTERNATE
POSTPONE_MS={16108001:20,17105001:260,17106001:300,20007001:300,
             11151101:2700,11161101:600}
