"""Native 15f behavior-event masks recovered from DX12 3718c10/37196bc.

Masks select visual behavior phases, not a numerical routine index. These
constants do not simulate damage, cooldown or resource costs.
"""
START = 0x001
CHANT = 0x002
PREPARE = 0x010
CHANT_ALTERNATE = 0x020
DEFAULT = 0x100
INTERRUPT = 0x200
FINISH = 0x400

def visual_element_flags(routine):
    """Exact native transform, independently useful for packet validation."""
    if not isinstance(routine, int) or not 0 <= routine <= 65535:
        raise ValueError('routine must be uint16')
    return (0x20 if routine & START else 0) | (2 if routine & (CHANT | CHANT_ALTERNATE) else 0) | (4 if routine & PREPARE else 0) | (1 if routine & DEFAULT else 0) | (0x10 if routine & INTERRUPT else 0) | (8 if routine & FINISH else 0)

def build_instant_visual_start(skill_id, actor_id, request_flow):
    """Explicit offline visual policy; invoke only after an actual valid 172."""
    from skill_protocol import build_cast_visual_probe
    return build_cast_visual_probe(skill_id, actor_id, request_flow,
                                   routine=START | DEFAULT)
