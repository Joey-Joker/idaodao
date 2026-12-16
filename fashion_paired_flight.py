"""携揽星河开关与双人轻功原入口。"""
from functools import lru_cache
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path

ENABLE = 1200015
DISABLE = 1200016
MODE = 18089
ORDINARY_ENTRY = 1200002
HELD_ENTRY = 1200030
ENTRIES = frozenset((ORDINARY_ENTRY, HELD_ENTRY))
ORDINARY_RISE = 1200003
ORDINARY_SLIDE = 1200004
HELD_SOURCE = 400699
CANCEL = 1300033
PASSENGER_LINK = 18091
VIEW_BUFFS = frozenset((18090, PASSENGER_LINK))
CHECKPOINT = 'held_paired_flight'
FLIGHT_BUFFS = range(18090, 18098)
TAKEOFF_BUFFS = frozenset((*FLIGHT_BUFFS, 11054, 11007, 11053, 11052, 19016, HELD_SOURCE))
SOURCE = Path(__file__).resolve().parent / 'static/mall/fashion_resources/holding_hands_flight_original_rows.json'
SOURCE_SHA = '64d9ad87bd3db1dea8b21eee7e44891781a195eddae01879484164f0d8f08954'
BUFF_SOURCE = SOURCE.with_name('holding_hands_flight_buff_definitions.json')
BUFF_SHA = '2ca20879bba5307d4e560698bfe48a893afdde7f8bb9fcd00e67ded7237a8faa'
ENABLE_SHA = '7bcb1f4163c3bb4538eaf1091b46a743e22ae03efa9210fb4a3de30740363525'
IDLE_POLICY = 'original-action-mode-read-only'
LINK_POLICY = 'original-paired-flight-component'


@dataclass(frozen=True)
class HeldCast:
    token: str
    request: bytes
    flow: int
    direction: float
    passenger: object
    scope: tuple
    root: int = HELD_ENTRY


def phase_packets(effects, cast, *, initiator):
    from skill_protocol import build_cast_visual_probe

    skill = effects.common['stage']
    source, target = effects.source.lease.actor, effects.target.lease.actor
    opening = skill == (1200031 if effects.skill == HELD_ENTRY else ORDINARY_RISE)
    landing = skill in (1200034, ORDINARY_SLIDE)
    result = []
    if initiator and opening:
        result.append(build_cast_visual_probe(effects.skill, source, cast.flow, routine=1,
                                              caster_direction=cast.direction,
                                              target=target if effects.skill == ORDINARY_ENTRY else None))
    stage = build_cast_visual_probe(skill, source, cast.flow, routine=0x101, caster_direction=cast.direction,
                                    target=None if landing else target)
    if landing:
        (_, slide), = effects.common['motion']
        stage = append_slide(stage, slide)
    result.append(stage)
    return result


def append_slide(packet, slide):
    from common_motion_protocol import append_events, build_descend_event

    velocity, gravity, factor, limit, _, _ = slide
    return append_events(packet, (build_descend_event(gravity=int(gravity), speed_factor=float(factor),
                          velocity=int(velocity), velocity_max=int(limit), start_time=0),))


def cancel_packets(effects, flow, direction, *, requester):
    from common_motion_protocol import append_events, build_soar_event
    from skill_protocol import build_cast_visual_probe

    passenger, leader = effects.source.lease.actor, effects.target.lease.actor
    recovery, fall, height, slide = effects.common['recovery']
    heading = effects.target.context['original_native_facing_radians']
    packets = []
    if requester:
        packets.append(build_cast_visual_probe(CANCEL, passenger, flow, routine=1, caster_direction=direction))
    packets.append(build_cast_visual_probe(CANCEL, passenger, flow, routine=0x101, caster_direction=direction))
    soar = build_cast_visual_probe(recovery, leader, flow, routine=0x101, caster_direction=heading)
    # 45的原接收器以当前高度为基准。其余字段不代填脚本的水平距离和速度倍率。
    packets.append(append_events(soar, (build_soar_event(height=height,distance=0,soar_time=0,
        slide_velocity=0,slide_velocity_max=0,slide_gravity=0,slide_speed_factor=1.),)))
    descend = build_cast_visual_probe(fall, leader, flow, routine=0x101, caster_direction=heading)
    packets.append(append_slide(descend, slide))
    return packets


def cancel_key(state, actor, now):
    if state is None:
        return None
    stamp = state['status'].get(CHECKPOINT)
    if stamp is None or stamp['participants'][1][2][0] != actor:
        return None
    row = state['buffs'].get(str(actor), {}).get(str(PASSENGER_LINK))
    if (row is None or row['until'] <= now or row['source'] != stamp['participants'][0][2][0]
            or (str(PASSENGER_LINK), row['serial']) not in stamp['anchors'][1]):
        return None
    return stamp['flight'], stamp['participants'][0], row['serial']


def clear_owned(state, actor, side):
    from native_buff_protocol import build_buff_remove

    stamp = state['status'].pop(CHECKPOINT)
    active = state['buffs'][str(actor)]
    packets = []
    for bid, serial in stamp['owned'][side]:
        row = active.get(bid)
        if row is not None and row['serial'] == serial:
            del active[bid]
            if row['native']:
                packets.append(build_buff_remove(actor, row['id'], serial))
    state['version'] += 1
    return packets


def visible_link(stamp, actor, row):
    if stamp is None or row['id'] not in VIEW_BUFFS:
        return None
    leader, passenger = stamp['participants']
    if actor == leader[2][0]:
        index, other = 0, passenger
    elif actor == passenger[2][0]:
        index, other = 1, leader
    else:
        return None
    if row['source'] == other[2][0] and (str(row['id']), row['serial']) in stamp['owned'][index]:
        return other[0], other[2]
    return None


def air_movement(state, context, now):
    from native_air_fact import bc_move

    stamp = state['status'].get(CHECKPOINT)
    if stamp is None or stamp['participants'][0][2] != context['scope']:
        return None
    if stamp['root'] == HELD_ENTRY and stamp['phase'] < 3:
        return None
    actor = context['scope'][0]
    link = state['buffs'].get(str(actor), {}).get('18090')
    if link is None or link['until'] <= now or visible_link(stamp, actor, link) is None:
        return None
    return bc_move(context)


@lru_cache(maxsize=1)
def original():
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('Original paired flight source changed')
    return json.loads(raw)


@lru_cache(maxsize=1)
def buff_definitions():
    raw = BUFF_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != BUFF_SHA:
        raise ValueError('Original paired flight Buff definitions changed')
    return {int(bid): row for bid, row in json.loads(raw)['rows'].items()}


def verify_enable(row):
    raw = json.dumps(row, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(raw).hexdigest() != ENABLE_SHA:
        raise ValueError('Original paired flight toggle changed')


def enabled(actor, buffs, learned, now):
    mode = buffs.get(str(MODE))
    return (ENABLE in learned and mode is not None and mode['source'] == actor and mode['until'] > now
            and mode.get('literal_book_source') == ENABLE
            and mode.get('literal_book_anchor', ENABLE) == ENABLE)


def project_idle(context, sample):
    fact = sample.get('native_paired_flight_idle')
    link_free = sample.get('native_move_link_free')
    follow = sample.get('native_paired_flight_link')
    if fact is None and link_free is None and follow is None:
        return context
    actor, map_id, scene, _ = context['scope']
    if (sample.get('actor'), sample.get('map_id'), sample.get('scene')) != (str(actor), map_id, scene):
        raise ValueError('Original paired flight idle sample identity mismatch')
    projected = dict(context)
    if fact is not None:
        if type(fact) is not dict or set(fact) != {'policy', 'mode'} or fact['policy'] != IDLE_POLICY:
            raise ValueError('Original paired flight idle sample provenance invalid')
        mode = fact['mode']
        if mode is not None and (type(mode) is not int or not 0 <= mode <= 32):
            raise ValueError('Original paired flight action mode invalid')
        projected['original_paired_flight_idle'] = mode == 3
    if link_free is not None:
        if type(link_free) is not bool:
            raise ValueError('Original movement-link slot sample invalid')
        projected['native_move_link_free'] = link_free
    if follow is not None:
        if type(follow) is not dict or set(follow) != {'policy', 'source', 'serial'} or follow['policy'] != LINK_POLICY:
            raise ValueError('Original paired flight movement-link provenance invalid')
        source, serial = follow['source'], follow['serial']
        if type(source) is not str or len(source) > 20 or not source.isascii() or not source.isdecimal():
            raise ValueError('Original paired flight movement-link source invalid')
        source = int(source)
        if (link_free is not False or not 0 < source < 2**64 or (source >> 48) & 15 != 1
                or source == actor or type(serial) is not int or not 0 < serial < 2**32):
            raise ValueError('Original paired flight movement-link instance invalid')
        projected['original_native_paired_flight_link'] = source, serial, sample['z_factor']
    return projected


def disable_row():
    from static.mall.fashion_resources.parse_skill_logical_source import entry_row
    return entry_row(original()['rows'][str(DISABLE)]['fields'])


def disable_cooldown():
    fields = original()['rows'][str(DISABLE)]['fields']
    # 与其他没有子技能的原记录相同，1B069CD写入本技能ID。
    return dict(id=DISABLE, cd_id=DISABLE, native_cd_ms=int(fields['m_fCDLength']),
                groups=[dict(id=group, duration_ms=duration, factor=factor) for group, duration, factor in
                        zip(fields['m_nGCDGroupIDArray'], fields['m_fGCDLengthArray'],
                            fields['m_fGCDFactorArray'], strict=True)])
