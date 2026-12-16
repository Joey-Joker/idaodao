"""Pure projections of bounded original instructions, not a motion policy.

No game calls, packets, native execution, paths, timers, or permissions. These
functions intentionally do not translate the original six-argument Slide atom
into event46: that server producer is not established by the saved client.
"""
import math
import struct


def f32(value):
    value = float(value)
    if not math.isfinite(value):
        raise ValueError('Finite original numeric input required')
    return struct.unpack('<f', struct.pack('<f', value))[0]


def _vector(values, size):
    if len(values) != size:
        raise ValueError('Exact field count required')
    return tuple(f32(v) for v in values)


def local_soar_goal(position, heading_xy, speed, a, b, c, d):
    """37178xx -> 3713A80 -> 2F5B1B0, before collision/curve execution.

    c is the native boolean (numeric equality with 1 in the Soar extractor).
    The incoming heading is already native normalized; this does not normalize
    or synthesize it. b is the effective height after the native reuse hook.
    """
    x, y, z = _vector(position, 3)
    hx, hy = _vector(heading_xy, 2)
    if type(c) is not bool:
        raise ValueError('Native extracted boolean required')
    speed, a, b, d = map(f32, (speed, a, b, d))
    distance = a if c else f32(a * f32(speed / 650.0))
    goal = (f32(x + f32(hx * distance)),
            f32(y + f32(hy * distance)), f32(z + b))
    return {'goal': goal, 'mode': 2 if c else 1,
            'controller_horizontal_speed': f32(speed * d),
            'duration': None, 'physical_success_verified': False}


def effect45_goal(position, fields):
    """2CC4607..4648: this direct handler only consumes payload+0.

    All seven fields are accepted so tests can distinguish decoding a field
    from actually consuming it. No assertion about all possible indirect users.
    """
    x, y, z = _vector(position, 3)
    height, _, _, _, _, _, _ = _vector(fields, 7)
    return {'goal': (x, y, f32(z + height)), 'mode': 1,
            'duration': None, 'physical_success_verified': False}


def effect46_pending(fields, scene_compression, player_speed):
    """2CC4761..482B + 1A29C9F..CEE; conditional main-player call args.

    This returns parameters only. 1A29C5E..C9D still requires matching Soar
    flow and IsAir, controller state 0x80000, or another native counter >0.
    iStartTime is decoded but the direct handler initializes delay to 0.
    """
    gravity, factor, velocity, terminal, _start_time = _vector(fields, 5)
    if type(scene_compression) is not bool:
        raise ValueError('Exact native flag required')
    multiplier = -1.0 if scene_compression else -2.0
    return {'pending_delay': 0.0, 'gravity': f32(gravity * multiplier),
            'horizontal_speed': f32(f32(player_speed) * factor),
            'vertical_velocity': f32(velocity * multiplier),
            'terminal_velocity': f32(terminal * multiplier),
            'freejump': False, 'mode': 0x40003,
            'activation_guards_required': True}


def descend_velocity_step(velocity, gravity, terminal, dt):
    """Original 2F557D1..55809 scalar subsection; not a full world tick."""
    velocity, gravity, terminal, dt = map(f32, (velocity, gravity, terminal, dt))
    if dt < 0:
        raise ValueError('Nonnegative caller delta required')
    updated = f32(velocity + f32(dt * gravity))
    if terminal > updated:
        return terminal, 0.0
    return updated, gravity
