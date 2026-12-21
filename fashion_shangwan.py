"""赏玩装备分派与原载具登乘生命周期。"""

from copy import copy, deepcopy
from contextlib import nullcontext
from dataclasses import dataclass, replace
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import struct
import time

import fashion_lotus_aircraft as aircraft
import fashion_bamboo_motion as bamboo_motion
from cooldown_protocol import CooldownRow, build_cooldown_instance
from fashion_skill_protocol import build_skill_change
from native_buff_protocol import build_buff_remove
from native_mount_status import FASHION_RIDE, MOUNT_GALLOP, SNOW_SLED_POSE
from native_skill_cooldowns import binding
from skill_support import SKILL_RESTRICTED
from skill_protocol import build_cast_visual_probe, decode_cast_request, request_body, response

ROOT = 20170000
NAME = '赏玩'
POLICY = 'original-shangwan-glider'
VEHICLE_OFF = 20200940
SWORD_GETOFF = 20200910
SWORD_BOOST = 20200929
SWORD_EFFECT = 401003
DRIVE_REQUEST = 0x77EF
DRIVE_SYNC = 0x77F0
TRAIN_BOARD = 20201521
TRAIN_JOIN = 20201522
TRAIN_LEAVE = 20201523
TRAIN_PERMIT = 401863
TRAIN_POSE = 401824
TRAIN_TAIL = 401828
TRAIN_LINK = 401827
TRAIN_MOVEMENT = frozenset((401823, 401825, 2102171, 2102172))
TRAIN_EFFECTS = frozenset((1007, *TRAIN_MOVEMENT, 401826, TRAIN_LINK, TRAIN_TAIL, 2102173, 2102174, 2102175))
TRAIN_GAZE = ((25, 1),)
MOTION = struct.Struct('>iiiBifiiifffffQ')
CAROUSEL_CONFIG = 4
CAROUSEL_WORK_TIME = 60
CAROUSEL_LIFETIME = 300
CAROUSEL_START = 0x7806
CAROUSEL_STOP = 0x7809
CAROUSEL_SEATS = frozenset((slot, action) for slot in (2, 3, 4) for action in (1, 2))
CAROUSEL_GUEST = 400407
CAROUSEL_SUMMON = 20182621
LANTERN_CONFIGS = frozenset((2, 3, 37))
# AircraftConfigTable m_AttachedSlots with native Air_CockPit (351).
COCKPIT_SLOTS = dict.fromkeys((10, 11, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24,
                             25, 26, 27, 28, 29, 30, 31, 32, 38, 39, 40, 42, 43,
                             44, 45, 46, 47, 53, 54), 1) | {3: 3, 5: 2, 6: 2}
# AircraftConfigTable m_bOnlyOwnerCanDrive defaults to false for these cockpits.
GUEST_COCKPITS = frozenset((3, 5, 6, 14, 17, 27, 28, 29))
# AircraftConfigTable m_PerMSecond and configurations with m_PerEnergy=0.
FUEL_INTERVAL_MS = 900
NO_FUEL_DRAIN = frozenset((CAROUSEL_CONFIG, 14, 17, 27, 28, 29))
LANTERN_DRIVER = 400252
FLOWER_KOI_FASHION = 4094
CRANE_CONFIG = 3
KITE_CONFIG = 10
KITE_ROPE = 400874
FIREWORK_COOLDOWNS = {2: 30, 37: 30}
SNOW_SLED = 4296
GALLOP_START, GALLOP_STOP = 1110001, 1110002
MOUNT_JUMP = 1109001
GALLOP_SPELLS = frozenset((GALLOP_START, GALLOP_STOP, MOUNT_JUMP))
TEETERBOARD_ID = 4049
TEETERBOARD_MENU = 400460
SNOWBALL_FASHION = 3142
SNOWBALL_START = 20182781
SNOWBALL_PREPARATION = 400611
SNOWBALL_ROLL = 400609
SNOWBALL_STOP = 20182778
SNOWBALL_AIR = 400601
SNOWBALL_JUMP_MARKER = 19050
BAMBOO_FASHION = 3177
BAMBOO_POSE = 400636
BAMBOO_AIR = 400637
BAMBOO_JUMP = 20182803
BAMBOO_PREP = 20182804
BAMBOO_DISMOUNT = 20182805
BAMBOO_LAND = 20182806
BAMBOO_ACTIONS = frozenset((BAMBOO_JUMP, BAMBOO_PREP, BAMBOO_DISMOUNT, BAMBOO_LAND))
BAMBOO_STAGE_EFFECTS = (dict.fromkeys((BAMBOO_AIR, 400640, 400641, 400643, 400644, 400645, 400647), BAMBOO_JUMP)
                        | dict.fromkeys((400639, 400642), BAMBOO_PREP))


@dataclass(frozen=True)
class Glider:
    config: int
    vehicle: int
    permit: int | None
    summon: int
    riding_buff: int | None
    leave_skills: tuple[int, ...]
    leave_delay: float
    guest_seat: int | None = 2
    birth_height: int = 200
    half_width: int = 250
    owner_seat: int = 1
    auto_board: bool = True
    energy: int = 1_000_000
    models: tuple[tuple[int, int], ...] | None = None
    guest_capacity: int = 1


@dataclass(frozen=True)
class GroundAction:
    permit: int
    summon: int


@dataclass(frozen=True)
class GroundRide(GroundAction):
    riding_buffs: tuple[int, ...]
    mount_status: bool = False
    speed_actions: tuple[tuple[int, int], ...] = ()


# FashionTable装备对应主技能410000组分派。离乘入口同时核对原载具表和乘坐Buff回调。
GLIDERS = {
    1015: Glider(14, 18, 401302, 20201223, None, (), 0., guest_seat=1,
                 birth_height=500, half_width=750, owner_seat=-1, auto_board=False, energy=2000),
    2572: Glider(2, 6, 410001, 20164114, LANTERN_DRIVER, (), 0., guest_seat=-1,
                 birth_height=500, half_width=200, owner_seat=-1, auto_board=False, energy=1000),
    2683: Glider(3, 7, 410002, 20164164, LANTERN_DRIVER, (), 0., guest_seat=-1,
                 birth_height=500, half_width=525, owner_seat=-1, auto_board=False, energy=1000,
                 guest_capacity=4),
    2805: Glider(17, 20, 401582, 20201374, None, (), 0., guest_seat=1,
                 birth_height=500, half_width=750, owner_seat=-1, auto_board=False, energy=2000),
    4034: Glider(CAROUSEL_CONFIG, 8, 410003, CAROUSEL_SUMMON, LANTERN_DRIVER, (), 0.,
                 guest_seat=-1, birth_height=0, half_width=900, owner_seat=-1, energy=0, guest_capacity=5),
    3121: Glider(5, 9, 400498, 20182668, None, (), 0., guest_seat=2,
                 birth_height=500, half_width=630, owner_seat=-1, auto_board=False, energy=1000),
    3661: Glider(6, 10, 400742, 20182935, None, (), 0., guest_seat=2,
                 birth_height=500, half_width=570, owner_seat=-1, auto_board=False, energy=1000,
                 guest_capacity=4),
    4356: Glider(KITE_CONFIG, 14, 400869, 20200794, KITE_ROPE, (), 0., guest_seat=None,
                 half_width=485, owner_seat=-1, auto_board=False),
    4465: Glider(16, 19, 401533, 20201345, 401519, (20201342,), 0.2),
    4482: Glider(18, 21, 401615, 20201386, 401616, (20201387, 20201342), 0.2),
    4850: Glider(19, 22, 401687, 20201439, 401688, (20201440,), 0.2),
    4985: Glider(20, 23, 401754, 20201479, 401755, (20201480,), 0.1),
    5226: Glider(21, 24, 401781, 20201494, 401782, (20201495, 20201480), 0.1),
    5267: Glider(22, 25, 401802, 20201501, 401801, (20201502,), 0.1, guest_seat=None, birth_height=3),
    5582: Glider(23, 26, 401830, 20201529, 401831, (20201530,), 0.2, half_width=500),
    5154: Glider(26, 29, 401964, 20201589, 401965, (20201590,), 0.1, guest_seat=None),
    5191: Glider(27, 30, 401983, 20201603, None, (), 0., guest_seat=1,
                 birth_height=500, half_width=750, owner_seat=-1, auto_board=False, energy=2000),
    5201: Glider(30, 33, 401987, 20201618, 401988, (20201619,), 0.1, guest_seat=None,
                 models=((30, 33), (31, 33), (32, 33))),
    5558: Glider(24, 27, 401860, 20201539, 401861, (20201540,), 0.1,
                 models=((24, 27), (25, 28), (25, 28))),
    6015: Glider(22, 25, 402024, 20201638, 402025, (20201639, 20201502), 0.1, guest_seat=None, birth_height=3),
    6016: Glider(22, 25, 402026, 20201641, 402027, (20201642, 20201502), 0.1, guest_seat=None, birth_height=3),
    6017: Glider(22, 25, 402028, 20201644, 402029, (20201645, 20201502), 0.1, guest_seat=None, birth_height=3),
    6055: Glider(37, 6, 402050, 20201658, LANTERN_DRIVER, (), 0., guest_seat=-1,
                 birth_height=500, half_width=200, owner_seat=-1, auto_board=False, energy=1000),
    6063: Glider(38, 38, 402051, 20201663, 402052, (20201664,), 0.1, guest_seat=None,
                 models=((38, 38), (39, 38), (40, 38))),
    6186: Glider(42, 28, 402156, 20201769, 402157, (20201770,), 0.1),
    6696: Glider(43, 40, 402366, 20201882, 402367, (20201883, 20201387), 0.2),
    6697: Glider(44, 40, 402368, 20201885, 402369, (20201886, 20201387), 0.2),
    6698: Glider(45, 40, 402370, 20201888, 402371, (20201889, 20201387), 0.2),
    6699: Glider(46, 40, 402372, 20201891, 402373, (20201892, 20201387), 0.2),
    6700: Glider(47, 41, 402374, 20201894, 402375, (20201895, 20201387), 0.2),
    6978: Glider(53, 45, 402561, 20202002, 402562, (20202003, 20201502), 0.1, guest_seat=None, birth_height=3),
    8138: Glider(54, 46, 402621, 20202025, 402622, (20202026, 20201387), 0.2),
}
GROUND_RIDES = {
    BAMBOO_FASHION: GroundRide(400648, 20182812, (BAMBOO_POSE,)),
    SNOW_SLED: GroundRide(400842, 20200768, (SNOW_SLED_POSE,), mount_status=True),
    4610: GroundRide(400926, 20200810, (400919, 400920), mount_status=True,
                     speed_actions=((20200812, 400921), (20200813, 400922))),
    5030: GroundRide(401267, 20200878, (400983, 400984, 400985), mount_status=True),
    5559: GroundRide(TRAIN_PERMIT, TRAIN_BOARD, (TRAIN_POSE, TRAIN_TAIL)),
    5560: GroundRide(401807, 20201510, (401813,)),
    5561: GroundRide(401808, 20201513, (401814,)),
    5686: GroundRide(401891, 20201569, (401892,)),
    5780: GroundRide(401908, 20201573, (401909, 401910), mount_status=True,
                     speed_actions=((20201575, 401911), (20201576, 401912))),
    5811: GroundRide(401953, 20201586, (401954, 401960, 401961), mount_status=True),
    6000: GroundRide(402000, 20201627, (401999,), mount_status=True),
    6014: GroundRide(402023, 20201637, (402020, 402021, 402022), mount_status=True),
    6357: GroundRide(402164, 20201772, (402161, 402162, 402163), mount_status=True),
    6362: GroundRide(402173, 20201777, (402174,)),
    6370: GroundRide(402178, 20201779, (402179,)),
    6371: GroundRide(402180, 20201781, (402181,)),
    6372: GroundRide(402182, 20201783, (402183,)),
    6373: GroundRide(402184, 20201785, (402185,)),
    6458: GroundRide(402276, 20201836, (402277,), mount_status=True),
    6970: GroundRide(402531, 20201968, (402529, 402536, 402537), mount_status=True),
    8196: GroundRide(402642, 20202058, (402643,)),
}
TEETERBOARD = GroundAction(400459, 20182633)
SNOWBALL = GroundAction(400610, SNOWBALL_START)
# 花开锦鲤的原装备说明与金鱼NPC模型均对应配置5。武器外观3121也使用该飞艇。
STYLES = GLIDERS | GROUND_RIDES | {
    FLOWER_KOI_FASHION: GLIDERS[3121],
    TEETERBOARD_ID: TEETERBOARD,
    SNOWBALL_FASHION: SNOWBALL,
}
GROUND_EFFECTS = {
    buff: (ride.summon, fid) for fid, ride in GROUND_RIDES.items() for buff in ride.riding_buffs
} | {
    buff: (spell, fid) for fid, ride in GROUND_RIDES.items() for spell, buff in ride.speed_actions
} | {
    buff: (spell, BAMBOO_FASHION) for buff, spell in BAMBOO_STAGE_EFFECTS.items()
}
PHYSICAL_CLOUDS = {
    8108506: Glider(28, 31, 401984, 20201608, None, (), 0., guest_seat=1,
                    birth_height=500, half_width=750, owner_seat=-1, auto_board=False, energy=2000),
    8108507: Glider(29, 32, 401985, 20201613, None, (), 0., guest_seat=1,
                    birth_height=500, half_width=750, owner_seat=-1, auto_board=False, energy=2000),
}
BOOK_GLIDERS = {
    20200913: Glider(11, 15, None, 20200913, 401002, (SWORD_GETOFF,), 0.),
    20201261: Glider(15, 15, None, 20201261, 401002, (SWORD_GETOFF,), 0.),
    20201242: replace(GLIDERS[1015], permit=None, summon=20201242),
    20201378: replace(GLIDERS[2805], permit=None, summon=20201378),
}
BOOK_NAMES = {20200913: '御剑', 20201261: '御剑·火', 20201242: '七彩祥云', 20201378: '羔飞'}
SWORD_BOOKS = frozenset((20200913,20201261))
VARIANTS = (*dict.fromkeys(STYLES.values()), *PHYSICAL_CLOUDS.values())
MOUNTED_SUMMONS = {ride.summon: ride for ride in GROUND_RIDES.values() if ride.mount_status}
SUMMONS = frozenset(style.summon for style in VARIANTS)
GROUND_ACTIONS = (frozenset(spell for ride in GROUND_RIDES.values() for spell, _ in ride.speed_actions)
                  | {TRAIN_LEAVE} | BAMBOO_ACTIONS)
CASTS = SUMMONS | GROUND_ACTIONS | BOOK_GLIDERS.keys() | {TRAIN_JOIN, SNOWBALL_STOP, SWORD_BOOST}
LEAVES = frozenset({VEHICLE_OFF, SWORD_GETOFF} | {spell for glider in GLIDERS.values() for spell in glider.leave_skills})


def equipped(c):
    profile = c.profile
    if ROOT not in profile.get('_literal_book_skills', ()):
        return None
    variant = next((STYLES[fid] for fid in profile['_literal_fashion_equipped'] if fid in STYLES), None)
    if variant is None:
        store = c.active[2].store
        if any(item.template_id in PHYSICAL_CLOUDS for item in store.state.equipped):
            from role_fashion_projection import project_role_fashion
            equipment = project_role_fashion(store.state, now=store.wall_clock())['equipment']
            variant = PHYSICAL_CLOUDS.get(equipment[28])
    if isinstance(variant, Glider) and variant.models is not None:
        config, vehicle = variant.models[profile['_role_gender']]
        return replace(variant, config=config, vehicle=vehicle)
    return variant


def riding(summons):
    group = summons.groups.get(ROOT)
    return group is not None and group['boarded']


def is_carousel(group):
    return group is not None and 'carousel_started' in group


def is_lantern(group):
    return group is not None and group['glider'].config in LANTERN_CONFIGS


def uses_shared_getoff(group):
    return group is not None and group['glider'].config in LANTERN_CONFIGS | {KITE_CONFIG}


@lru_cache(maxsize=1)
def lantern_material():
    raw = (Path(__file__).with_name('static') / 'movement/lantern_original.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != '61788f90401934466f0e2d1cbbc254209831da65544091cfca6386d1519c8504':
        raise ValueError('原孔明灯动作定义不符')
    return json.loads(raw)


@lru_cache(maxsize=1)
def snowball_material():
    raw = (Path(__file__).with_name('static') / 'mall/fashion_resources/snowball_original.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'fb2d4a504a459fe099d473b017cd743a39928b91328797d83f300c1ab053c641':
        raise ValueError('原雪球动作定义不符')
    return json.loads(raw)


@lru_cache(maxsize=1)
def bamboo_material():
    raw = (Path(__file__).with_name('static') / 'mall/fashion_resources/bamboo_ride_original.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != 'aef0f45d4aae5184096b5d39b1b06d66a89bfff182be52a952976acdee7f4cf2':
        raise ValueError('原竹马动作定义不符')
    return json.loads(raw)


def clear_bamboo_stages(entry, state, packets):
    owned = state['buffs'].get(str(entry.actor), {})
    for buff, source in BAMBOO_STAGE_EFFECTS.items():
        effect = owned.get(str(buff))
        if (effect is not None and effect.get('literal_book_source') == source
                and effect.get('literal_book_anchor') == ROOT and effect['source'] == entry.actor):
            del owned[str(buff)]
            packets.append(build_buff_remove(entry.actor, buff, effect['serial']))


def carousel_sync(group, *, started, now):
    # 1C62610 subtracts iPass_time from the local performance counter before converting to seconds.
    elapsed = 0 if started is None else round((now - started) / time.get_clock_info('perf_counter').resolution)
    mid = CAROUSEL_STOP + 2 if started is None else CAROUSEL_START + 2
    return response(mid, struct.pack('>Qi', group['aircraft'], max(0, min(elapsed, 0x7fffffff))))


def carousel_seat(group, actor, seat, action, *, now, ready):
    selection = (seat, action)
    occupied = group['carousel_seats']
    if selection == (aircraft.RELEASE_SEAT, 1):
        selection = None
    elif selection not in CAROUSEL_SEATS or any(
            rider != actor and chosen == selection for rider, chosen in occupied.items()):
        ready = False
    ready = (ready and group['boarded'] and now < group['expires']
             and group['carousel_started'] is None)
    if ready:
        if selection is None:
            occupied.pop(actor, None)
        else:
            occupied[actor] = selection
    return [aircraft.seat_result(group['aircraft'], seat, action, 0 if ready else SKILL_RESTRICTED)]


def carousel_seat_deltas(group, previous, current):
    # 37564C0 compares the attachment slot before applying its action. Release first
    # when someone changes places, including a move to the same horse's other position.
    rid, vehicle = group['aircraft'], group['vehicle']
    return [aircraft.seat_sync(rid, actor, seat, None, vehicle=vehicle)
            for actor, seat in previous.items() if current.get(actor) != seat] + [
                aircraft.seat_sync(rid, actor, None, seat, vehicle=vehicle)
                for actor, seat in current.items() if previous.get(actor) != seat]


def add_carousel_guest(entry, scope, owner):
    state = entry.fresh_state(scope)
    worker = copy(entry)
    worker.state = state
    packets = []
    worker.add_buff(state, entry.actor, CAROUSEL_GUEST, 0, packets, source=owner,
                    lifetime='cosmetic-scene', literal_book=True)
    if worker.serial == entry.serial:
        return None
    buff = state['buffs'][str(entry.actor)][str(CAROUSEL_GUEST)]
    buff.update(literal_book_source=CAROUSEL_SUMMON, literal_book_anchor=ROOT)
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    return packets


def remove_carousel_guest(entry, scope, serial):
    if entry.scope != scope:
        return []
    buffs = entry.state['buffs'].get(str(entry.actor), {})
    buff = buffs.get(str(CAROUSEL_GUEST))
    if buff is None or buff['serial'] != serial:
        return []
    del buffs[str(CAROUSEL_GUEST)]
    return [build_buff_remove(entry.actor, CAROUSEL_GUEST, serial)]


def permit_skills(variant):
    from literal_skill_books import buff_material

    frames = buff_material()[variant.permit]['functions']['PersistFunc']['frames']
    return tuple(int(op['arguments'][0]['value']) for frame in frames for op in frame['operations']
                 if op['operation_name'] == 'LearnSkill')


def sync_permit(entry, scope, glider):
    """Publish the equipment's own temporary skill and revoke the previous one."""
    current = entry.state['buffs'].get(str(entry.actor), {}) if entry.scope == scope and entry.state else {}
    owned = [(variant, current[str(variant.permit)]) for variant in VARIANTS
             if str(variant.permit) in current and current[str(variant.permit)].get('literal_book_source') == ROOT]
    matching = (glider is None and not owned or
                glider is not None and len(owned) == 1 and owned[0][0].permit == glider.permit)
    retired = [marker for variant, buff in ((TEETERBOARD, TEETERBOARD_MENU), (SNOWBALL, SNOWBALL_PREPARATION),
                                            (SNOWBALL, SNOWBALL_ROLL), (SNOWBALL, SNOWBALL_AIR))
               if (marker := current.get(str(buff))) is not None
               and marker.get('literal_book_source') == variant.summon
               and (glider is not variant or marker['until'] <= entry.clock())]
    if matching and not retired:
        return []
    state = entry.fresh_state(scope)
    worker = copy(entry)
    packets = []
    for marker in retired:
        del state['buffs'][str(entry.actor)][str(marker['id'])]
        packets.append(build_buff_remove(entry.actor, marker['id'], marker['serial']))
    if not matching:
        for variant, buff in owned:
            del state['buffs'][str(entry.actor)][str(variant.permit)]
            packets.append(build_buff_remove(entry.actor, variant.permit, buff['serial']))
            packets.extend(build_skill_change(spell, forget=True, source_type=1) for spell in permit_skills(variant))
        if glider is not None:
            worker.add_buff(state, entry.actor, glider.permit, 0, packets,
                            lifetime='cosmetic-scene', literal_book=True)
            state['buffs'][str(entry.actor)][str(glider.permit)].update(literal_book_source=ROOT, literal_book_anchor=ROOT)
            packets.extend(build_skill_change(spell, forget=False, source_type=1) for spell in permit_skills(glider))
    entry.scope, entry.state, entry.serial = scope, state, worker.serial
    return packets


def add_riding_buff(entry, state, serial, packets, glider, *, anchor=ROOT):
    worker = copy(entry)
    worker.serial = serial
    worker.add_buff(state, entry.actor, glider.riding_buff, 0, packets, lifetime='cosmetic-scene',
                    literal_book=True)
    if worker.serial == serial:
        raise ValueError('当前状态无法登乘')
    buff = state['buffs'][str(entry.actor)][str(glider.riding_buff)]
    buff.update(literal_book_source=glider.summon, literal_book_anchor=anchor)
    return worker.serial


def riding_buff(group, entry):
    if group['buff_serial'] is None or entry.scope != group['scope'] or entry.state is None:
        return None
    buff = entry.state['buffs'].get(str(entry.actor), {}).get(str(group['glider'].riding_buff))
    if buff is not None and buff['serial'] == group['buff_serial']:
        return buff


def remove_riding_buff(group, entry):
    buff = riding_buff(group, entry)
    group['buff_serial'] = None
    packets = []
    sword = group['glider'].summon in SWORD_BOOKS and entry.scope == group['scope'] and entry.state is not None
    if sword:
        before=deepcopy(entry.state)
        owned=entry.state['buffs'].get(str(entry.actor),{})
        active=owned.get(str(SWORD_EFFECT))
        if active is not None and active['serial']==group.get('blast_serial'):
            del owned[str(SWORD_EFFECT)]
            packets.append(build_buff_remove(entry.actor,SWORD_EFFECT,active['serial']))
    if buff is not None:
        del entry.state['buffs'][str(entry.actor)][str(buff['id'])]
        packets.append(build_buff_remove(entry.actor, buff['id'], buff['serial']))
    if sword:
        from fashion_temporary_skills import changes
        packets.extend(changes(entry,before,entry.state))
    if group['glider'].config == CRANE_CONFIG and entry.scope == group['scope'] and entry.state is not None:
        action = lantern_material()['crane_action']
        owned = entry.state['buffs'].get(str(entry.actor), {})
        key = str(action['buff'])
        audio = owned.get(key)
        if audio is not None and audio.get('literal_book_source') == action['trigger'] and audio.get('literal_book_anchor') == ROOT:
            del owned[key]
            packets.append(build_buff_remove(entry.actor, audio['id'], audio['serial']))
    return packets


def cleanup(group, entry):
    owner = group['scope'][0]
    glider = group['glider']
    rid = group['aircraft']
    out = [aircraft.getoff(rid, owner, vehicle=glider.vehicle)] if group['boarded'] else []
    out.append(aircraft.leave(rid))
    out.extend(remove_riding_buff(group, entry))
    return out


def snowball_state(entry, scope, buff):
    if entry.scope != scope or entry.state is None:
        return None
    marker = entry.state['buffs'].get(str(entry.actor), {}).get(str(buff))
    if (marker is not None and marker['source'] == entry.actor
            and marker.get('literal_book_source') == SNOWBALL_START and marker.get('literal_book_anchor') == ROOT):
        return marker


def on_snowball_jump(entry, state, target, jump, packets, *, now):
    from native_entry_skills import args

    active = state['buffs'][str(target)]
    roll = active.get(str(SNOWBALL_ROLL))
    if (roll is None or roll['source'] != target or roll['until'] <= now
            or roll.get('literal_book_source') != SNOWBALL_START or roll.get('literal_book_anchor') != ROOT):
        return
    frame = snowball_material()['buff']['definition']['functions']['BuffInFunc']['frames'][0]
    clear, add = map(args, frame['operations'])
    ground = active.pop(clear[-1], None)
    if ground is not None and ground['native']:
        packets.append(build_buff_remove(target, ground['id'], ground['serial']))

    air_id = int(add[2])
    forever = math.isinf(jump['until'])
    milliseconds = 0 if forever else max(1, math.ceil((jump['until']-now)*1000))
    serial = entry.serial
    entry.add_buff(state, target, air_id, milliseconds, packets, source=target, at=now,
                   lifetime='cosmetic-scene' if forever else None, literal_book=True)
    if entry.serial != serial:
        active[str(air_id)].update(literal_book_source=SNOWBALL_START,literal_book_anchor=ROOT,
                                   snowball_air_pair=(roll['serial'],jump['serial']))


def reconcile_snowball_air(entry, state, target, packets):
    if state is None:
        return
    active = state['buffs'].get(str(target), {})
    air = active.get(str(SNOWBALL_AIR))
    if air is None or 'snowball_air_pair' not in air:
        return
    roll, jump = (active.get(str(buff)) for buff in (SNOWBALL_ROLL, SNOWBALL_JUMP_MARKER))
    now = entry.clock()
    if (roll is not None and jump is not None and min(roll['until'],jump['until']) > now
            and air['snowball_air_pair'] == (roll['serial'],jump['serial'])):
        return
    del active[str(SNOWBALL_AIR)]
    state['version'] += 1
    packets.append(build_buff_remove(target, SNOWBALL_AIR, air['serial']))


def advance_snowball(summons, scope, entry):
    packets = []
    if entry.scope == scope:
        reconcile_snowball_air(entry, entry.state, entry.actor, packets)
    preparation = snowball_state(entry, scope, SNOWBALL_PREPARATION)
    rolling = snowball_state(entry, scope, SNOWBALL_ROLL)
    if preparation is None and rolling is None:
        return packets
    saved = summons.c.active[2].store.state
    leaving = saved.powers[0][0] <= 0 or saved.travel['pending'] is not None or riding(summons)
    if not leaving and (preparation is None or entry.clock() < preparation['until']):
        return packets

    worker = copy(entry)
    state = entry.fresh_state(scope)
    owned = state['buffs'][str(entry.actor)]
    if (not leaving and str(SNOWBALL_ROLL) not in owned
            and not entry.members(state, entry.actor, 'ID', 1012, entry.clock())):
        # 离线路由以原三秒准备为起点。滚动由原停止技能或本场景的状态清理结束。
        worker.add_buff(state, entry.actor, SNOWBALL_ROLL, 0, packets, lifetime='cosmetic-scene', literal_book=True)
        if worker.serial != entry.serial:
            owned[str(SNOWBALL_ROLL)].update(literal_book_source=SNOWBALL_START, literal_book_anchor=ROOT)
    for marker in (preparation, rolling if leaving else None):
        if marker is not None:
            del owned[str(marker['id'])]
            packets.append(build_buff_remove(entry.actor, marker['id'], marker['serial']))
    reconcile_snowball_air(entry, state, entry.actor, packets)
    entry.state, entry.serial = state, worker.serial
    return packets


def stop_snowball(summons, scope, request):
    entry = summons.c.active[0].entry_skills
    if equipped(summons.c) is not SNOWBALL or snowball_state(entry, scope, SNOWBALL_ROLL) is None:
        raise ValueError('当前没有可停止的雪球')
    row = snowball_material()['stop']['row']
    state = entry.fresh_state(scope)
    context = dict(scope=scope, literal_book_root=ROOT, target=entry.actor)
    entry.check(row, state, context)
    packets = []
    entry.operations(row, 'LogicFunc', state, context, packets)
    reconcile_snowball_air(entry, state, entry.actor, packets)
    visual = build_cast_visual_probe(SNOWBALL_STOP, entry.actor, request['request_flow'], routine=1,
                                     caster_direction=request['caster_direction'])
    entry.state = state
    return [visual, *packets]


def poll(summons, scope):
    if scope is None:
        return bamboo_motion.poll(summons, scope, False)
    c = summons.c
    entry = c.active[0].entry_skills
    glider = equipped(c)
    group = summons.groups.get(ROOT)
    out = bamboo_motion.poll(summons, scope, glider is GROUND_RIDES[BAMBOO_FASHION])
    if group is not None:
        active = group['glider']
        allowed = (active.summon in c.profile['_literal_book_skills'] if active.summon in BOOK_GLIDERS
                   else active == glider)
        missing_buff = group['buff_serial'] is not None and riding_buff(group, entry) is None
        if (scope != group['scope'] or not allowed or c.active[2].store.state.powers[0][0] <= 0
                or missing_buff
                or group['leave_at'] is not None and summons.clock() >= group['leave_at']
                or is_carousel(group) and summons.clock() >= group['expires']):
            packets = summons.clear_group(ROOT)
            if group['scope'] == scope:
                out.extend(packets)
        elif is_carousel(group) and group['carousel_started'] is not None:
            now = summons.clock()
            if now - group['carousel_started'] >= CAROUSEL_WORK_TIME:
                group['carousel_started'] = None
                out.append(carousel_sync(group, started=None, now=now))
        elif 'blast_serial' in group:
            active=entry.state['buffs'].get(str(entry.actor),{}).get(str(SWORD_EFFECT))
            if active is None or active['serial']!=group['blast_serial'] or active['until']<=summons.clock():
                del group['blast_serial']
                out.append(aircraft.blast_sync(group['aircraft'],False))
        if summons.groups.get(ROOT) is group and group['fuel_deadline'] is not None:
            team = summons._online_team()
            with team.registry.lock if team is not None else nullcontext():
                expire_fuel(group, summons.clock())
                if 'fuel_notice' in group and not group['owner_fuel_synced']:
                    group['owner_fuel_synced'] = True
                    out.append(group['fuel_notice'])
    if glider is SNOWBALL:
        out.extend(advance_snowball(summons, scope, entry))
    out.extend(sync_permit(entry, scope, glider))
    return out


def shared_binding(summons, actor, spell):
    cd = binding(spell)
    if cd is None or not any(g['id'] == 67 and g['duration_ms'] > 0 for g in cd['groups']):
        return None
    now = summons.clock()
    if any(g['duration_ms'] > 0 and now < summons.cooldowns.get((actor, g['id']), 0)
           for g in cd['groups']):
        raise ValueError('赏玩尚在共享冷却')
    return cd


def root_cooldown(summons, actor, *, start=False, cd_binding=None):
    # 重连统一由FashionSummons的实际提交记录同步，避免重复type0回执。
    if not start:
        return []
    now = summons.clock()
    cd = binding(ROOT) if cd_binding is None else cd_binding
    group, = (g for g in cd['groups'] if g['id'] == 0)
    duration = int(group['duration_ms'])
    until = now + duration / 1000
    summons.cooldowns[(actor, 0)] = until
    summons.performance_gcd = actor, until, duration
    return [build_cooldown_instance([CooldownRow(0, 0, duration, duration)]),
            *summons._install_shared_groups(actor, cd, now)]


def spawn(summons, scope, request, glider, *, checked_sample=None):
    from literal_skill_books import before_cast, material
    from native_fashion_summons import prepare_cast_state

    c = summons.c
    store = c.active[2].store
    entry = c.active[0].entry_skills
    actor, map_id, scene, _ = scope
    flow, spell = request['request_flow'], request['spell_id']
    root_cast = spell == ROOT
    cd = shared_binding(summons, actor, spell)
    direction = request['caster_direction']
    team = summons._online_team()
    lotus = summons.groups.get(aircraft.ROOT)
    if riding(summons) or lotus is not None and lotus['boarded'] or (
            team is not None and team.registry.lotus_guests.riding(team.lease, scope)):
        raise ValueError('请先离开当前载具')
    if store.state.powers[0][0] <= 0 or store.state.travel.get('pending') is not None:
        raise ValueError('当前状态无法使用赏玩')
    if not math.isfinite(direction):
        raise ValueError('施放方向无效')
    sample = checked_sample
    if glider is SNOWBALL and sample is None:
        raise ValueError('大大雪球的施放空间尚未确认')
    if sample is None and summons.terrain is not None:
        sample = summons.terrain.player_sample(scene, actor, map_id)
    if sample is None or sample['native_status']['battle']['known'] is not True:
        raise ValueError('无法确认当前角色位置或战斗状态')

    rows = material()['rows']
    child = spell if spell in GROUND_ACTIONS else glider.summon
    row = rows[child]
    if summons.clock() < summons.cooldowns.get((actor, child), 0):
        raise ValueError('赏玩尚在冷却')
    before = entry.fresh_state(scope)
    anchor = spell if spell in BOOK_GLIDERS else ROOT
    context = dict(scope=scope, powers=store.state.powers, literal_book_root=anchor,
                   battle=sample['native_status']['battle']['value'],
                   position=(*sample['physical_position'], sample['position'][3]),
                   wire_position=tuple(sample['position']))
    if spell in BOOK_GLIDERS:
        context['target'] = actor
    if root_cast:
        entry.check(rows[ROOT], before, context)
        before_cast(entry, rows[ROOT], before, context)
        frame, = (f for f in rows[ROOT]['functions']['LogicFunc']['frames']
                  if any(op['operation_name'] == 'CastSkill' and
                         int(op['arguments'][2]['value']) == child for op in f['operations']))
        if not entry.condition(frame['conditions'], before, context):
            raise ValueError('当前穿戴或驾驶状态无法再次使用赏玩')
    entry.check(row, before, context)
    before_cast(entry, row, before, context)
    if isinstance(glider, GroundAction):
        if entry.authority is None:
            raise ValueError('当前场景的骑乘状态尚未就绪')
        snapshot = entry.authority('snapshot', dict(spell=spell, flow=flow, target=0, observe_only=True))
        if snapshot['scope'] != scope:
            raise ValueError('角色或场景已改变')
        operations = []
        bamboo = child in (BAMBOO_JUMP, BAMBOO_DISMOUNT)
        on_operation = (lambda name, values: operations.append((name, values))) if bamboo else None
        state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=ROOT,
                                                    precast=True, logic=True, on_operation=on_operation)
        visual = [build_cast_visual_probe(ROOT, actor, flow, routine=1)] if spell == ROOT else []
        packet = build_cast_visual_probe(child, actor, flow, routine=1, caster_direction=direction)
        if bamboo:
            packet, motion = bamboo_motion.prepare(packet, operations)
        store._commit(deepcopy(store.state))
        entry.cancel('other_accepted_cast')
        entry.state, entry.scope, entry.serial = state, scope, serial
        if not bamboo or not bamboo_motion.arm(summons, scope, entry, sample, direction, motion,
                                                 jumping=child == BAMBOO_JUMP):
            visual.append(packet)
        summons.cooldowns[actor, child] = summons.clock() + row['cdLength'] / 1000
        if cd is not None:packets.extend(root_cooldown(summons, actor, start=True, cd_binding=cd))
        event = {TEETERBOARD: 'fashion_teeterboard_menu_opened',
                 SNOWBALL: 'fashion_snowball_prepared'}.get(glider, 'fashion_ground_ride_committed')
        summons.emit(event, spell=spell, flow=flow, owner=actor, policy=POLICY)
        return [*packets, *visual]

    state, serial, packets = prepare_cast_state(entry, row, scope, sample, store, anchor=anchor, precast=True,
                                                target=actor if spell in BOOK_GLIDERS else None)
    previous_group = summons.groups.get(ROOT)
    if previous_group is not None and (previous_buff := riding_buff(previous_group, entry)) is not None:
        own = state['buffs'].get(str(actor), {})
        if own.get(str(previous_buff['id'])) == previous_buff:
            # clear_group publishes this removal after the replacement commits.
            del own[str(previous_buff['id'])]
    buff_serial = None
    if glider.riding_buff is not None and (glider.auto_board or glider.config == KITE_CONFIG):
        before_riding=deepcopy(state) if spell in SWORD_BOOKS else None
        buff_serial = serial = add_riding_buff(entry, state, serial, packets, glider, anchor=anchor)
        if before_riding is not None:
            from fashion_temporary_skills import changes
            packets.extend(changes(entry,before_riding,state))

    next_serial = summons.serial + 1
    identity = f'fashion-shangwan:{c.session_nonce}:{scope}:{next_serial}'.encode()
    rid = int.from_bytes(hashlib.sha256(identity).digest()[:8], 'big')
    position = aircraft.birth_position(sample, glider.birth_height)
    enter = aircraft.enter(rid, actor, position, direction, config=glider.config, energy=glider.energy)
    board = [aircraft.board(rid, actor, vehicle=glider.vehicle, seat=glider.owner_seat)] if glider.auto_board else []
    visual = [build_cast_visual_probe(ROOT, actor, flow, routine=1)] if spell == ROOT else []
    visual.append(aircraft.cast_result(actor, flow, spell=glider.summon, direction=direction))
    store._commit(deepcopy(store.state))
    previous = summons.clear_group(ROOT)
    entry.cancel('other_accepted_cast')
    entry.state, entry.scope, entry.serial = state, scope, serial
    summons.serial = next_serial
    cockpit = COCKPIT_SLOTS.get(glider.config)
    seat = (cockpit, 1) if glider.auto_board and cockpit == glider.owner_seat else None
    fuel_deadline = (None if glider.config in NO_FUEL_DRAIN
                     else round(summons.clock() * 1000) + glider.energy * FUEL_INTERVAL_MS)
    group = dict(scope=scope, glider=glider, aircraft=rid, buff_serial=buff_serial,
                 vehicle=glider.vehicle, position=position, z_factor=sample['z_factor'], half_width=glider.half_width,
                 enter=enter, boarded=glider.auto_board, cockpit_slot=cockpit, seat=seat,
                 direction=direction, leave_at=None, guest_pilot=None,
                 fuel_deadline=fuel_deadline, owner_fuel_synced=False)
    if glider.config == CAROUSEL_CONFIG:
        group.update(carousel_started=None, carousel_seats={}, expires=summons.clock() + CAROUSEL_LIFETIME)
    summons.groups[ROOT] = group
    if row['cdLength'] > 0:
        summons.cooldowns[actor, glider.summon] = summons.clock() + row['cdLength'] / 1000
    if cd is not None:packets.extend(root_cooldown(summons, actor, start=True, cd_binding=cd))
    if team is not None:
        team.registry.lotus_guests.publish(team.lease, group)
    summons.emit('fashion_aircraft_committed', spell=spell, flow=flow, owner=actor, aircraft=rid,
                 config=glider.config, policy=POLICY)
    return [*previous, *packets, enter, *board, *visual]


def boost(summons,scope,group,request):
    from literal_skill_books import material
    from native_fashion_summons import prepare_cast_state
    from native_skill_cooldowns import binding,build_skill_cooldown

    c=summons.c;entry=c.active[0].entry_skills;store=c.active[2].store
    actor,map_id,scene,_=scope
    if (group is None or group['scope']!=scope or group['glider'].summon not in SWORD_BOOKS
        or not group['boarded'] or group['leave_at'] is not None or riding_buff(group,entry) is None
        or 'fuel_notice' in group or not entry.handles(SWORD_BOOST) or store.state.powers[0][0]<=0
        or store.state.travel.get('pending') is not None):
        raise ValueError('当前御剑载具不可加速')
    if summons.clock()<summons.cooldowns.get((actor,SWORD_BOOST),0):
        raise ValueError('御剑加速尚在冷却')
    sample=summons.terrain.player_sample(scene,actor,map_id)
    direction=request['caster_direction']
    if sample is None or not math.isfinite(direction):raise ValueError('无法确认当前角色位置或方向')
    row=material()['rows'][SWORD_BOOST]
    invoked=[]
    state,serial,packets=prepare_cast_state(entry,row,scope,sample,store,anchor=group['glider'].summon,
        precast=True,logic=True,target=actor,on_operation=lambda op,args:invoked.append(args) if op=='AirSetBlastGear' else None)
    applied=state['buffs'].get(str(actor),{}).get(str(SWORD_EFFECT))
    if invoked!=[['EventSource','1']] or applied is None or applied['serial']!=serial or serial==entry.serial:
        raise ValueError('原御剑加速回调未生效')
    duration=int(row['cdLength'])
    visual=build_cast_visual_probe(SWORD_BOOST,actor,request['request_flow'],routine=0x101,caster_direction=direction)
    cooldown=build_skill_cooldown(binding(SWORD_BOOST),total_ms=duration)
    store._commit(deepcopy(store.state))
    entry.cancel('other_accepted_cast')
    entry.state,entry.scope,entry.serial=state,scope,serial
    group['blast_serial']=serial
    summons.cooldowns[actor,SWORD_BOOST]=summons.clock()+duration/1000
    return [*packets,visual,aircraft.blast_sync(group['aircraft'],True),cooldown]


@lru_cache(maxsize=1)
def gallop_rows():
    path = Path(__file__).with_name('static') / 'movement/mounted_gallop_original.json'
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != '858e814ad78e92dc34b77bd4a204974699d63345b9519e8413d7b5dd0f74dd73':
        raise ValueError('原疾驰技能定义不符')
    return {int(spell): record['row'] for spell, record in json.loads(raw)['skills'].items()}


def cast_gallop(summons, scope, request):
    from fashion_speed_skills import stage
    from fashion_temporary_skills import changes
    from literal_skill_books import before_cast, outgoing
    from native_basic_attacks import interrupt
    from native_common_skills import apply_skill_out, mount_replacement_allowed
    from native_mount_status import reconcile_fashion_ride, stage_speed

    entry = summons.c.active[0].entry_skills
    store = summons.c.active[2].store
    actor = scope[0]
    spell, flow, direction = (request[key] for key in ('spell_id', 'request_flow', 'caster_direction'))
    if spell == MOUNT_JUMP:
        from native_buff_protocol import build_buff_add
        before = entry.fresh_state(scope)
        if not mount_replacement_allowed(entry, before):
            raise ValueError('请先骑乘坐骑再跳跃')
        entry.serial = (entry.serial + 1) & 0xffffffff
        return [
            build_cast_visual_probe(spell, actor, flow, routine=1, caster_direction=direction),
            build_buff_add(actor, 11019, actor, entry.serial, 2000),
        ]
    before = entry.fresh_state(scope)
    fashion_ride = before['status'].get(FASHION_RIDE)
    normal_ride = fashion_ride is None and mount_replacement_allowed(entry, before)
    snow_sled = fashion_ride is not None and fashion_ride[0] == SNOW_SLED_POSE
    if not (normal_ride or snow_sled):
        raise ValueError('请先骑乘可疾驰的坐骑')
    if store.state.travel.get('pending') is not None or not math.isfinite(direction):
        raise ValueError('当前状态无法使用疾驰')
    context = entry.authority('snapshot', dict(spell=spell, flow=flow, target=0, observe_only=True))
    if context['scope'] != scope:
        raise ValueError('角色或场景已改变')
    row = gallop_rows()[spell]
    entry.check(row, before, context)
    before_cast(entry, row, before, context)
    ride = before['buffs'][str(actor)]['11017']

    state, worker, packets = deepcopy(before), copy(entry), []
    worker.state = state
    interrupt(state)
    apply_skill_out(worker, row, state, context, packets, prior_state=before, recipient=entry)
    outgoing(entry, row, state, context, packets, before)
    reconcile_fashion_ride(worker, state, packets)
    if state['buffs'].get(str(actor), {}).get('11017') != ride or state['status'].get(FASHION_RIDE) != fashion_ride:
        raise ValueError('当前骑乘状态已改变')
    worker.operations(row, 'LogicFunc', state, context, packets)
    if spell == GALLOP_START and worker.serial != entry.serial:
        state['buffs'][str(actor)][str(MOUNT_GALLOP)]['gallop_ride_serial'] = ride['serial']
    packets.extend(changes(entry, before, state))
    if normal_ride:
        stage_speed(entry, state, context, packets)
    else:
        state = stage(entry, state, context, packets)
    state['version'] += 1
    packets.append(build_cast_visual_probe(spell, actor, flow, routine=1, caster_direction=direction))
    entry.cancel('other_accepted_cast')
    entry.state, entry.scope, entry.serial = state, scope, worker.serial
    return packets


def drive(group, packet):
    # 3BD6010 consumes the 3BD50F0 movement record and one request-only byte.
    body = request_body(DRIVE_REQUEST, packet)
    if len(body) != MOTION.size + 1:
        raise ValueError('原载具移动请求大小不符')
    fields = MOTION.unpack_from(body)
    floats = (fields[5], *fields[9:14])
    if fields[3] != group['position'][3] or not all(map(math.isfinite, floats)):
        raise ValueError('原载具移动位置或方向无效')
    group['position'] = fields[:4]
    group['direction'] = fields[9]
    # 3BD6150 reads the server-owned aircraft RID, a timing field and the same record.
    group['motion'] = response(DRIVE_SYNC, struct.pack('>QI', group['aircraft'], 0) + body[:-1])
    group['motion_guest'] = group['guest_pilot']
    group.pop('parked_motion', None)
    return group['motion']


def aircraft_fuel(group, now):
    deadline = group['fuel_deadline']
    if deadline is None:
        return group['glider'].energy
    remaining = max(0, deadline - round(now * 1000))
    return (remaining + FUEL_INTERVAL_MS - 1) // FUEL_INTERVAL_MS


def expire_fuel(group, now):
    if group['fuel_deadline'] is not None and 'fuel_notice' not in group and not aircraft_fuel(group, now):
        group['fuel_notice'] = aircraft.energy_notify(group['aircraft'], 0)
        leave_cockpit(group, now)


def aircraft_enter(group, fuel):
    glider = group['glider']
    return aircraft.enter(group['aircraft'], group['scope'][0], group['position'], group['direction'],
                          config=glider.config, energy=fuel)


def leave_cockpit(group, now):
    group['seat'] = None
    group['guest_pilot'] = None
    if 'motion' in group:
        group['parked_motion'] = group.pop('motion')
    group['enter'] = aircraft_enter(group, aircraft_fuel(group, now))


def cockpit_control(group, mid, packet, *, valid, now, guest=None):
    taking = mid == aircraft.TAKE_SEAT_REQUEST
    try:
        body = request_body(mid, packet)
        if taking:
            seat = struct.unpack('>ii', body)
        elif body != b'\x00':
            return []
    except (ValueError, struct.error):
        return []
    has_control = group['seat'] is not None and group['guest_pilot'] is guest
    if taking:
        allowed = (valid and 'fuel_notice' not in group and seat == (group['cockpit_slot'], 1)
                   and (group['seat'] is None or has_control))
        if allowed:
            group['seat'], group['guest_pilot'] = seat, guest
        return [aircraft.seat_result(group['aircraft'], *seat, 0 if allowed else SKILL_RESTRICTED)]
    allowed = valid and has_control
    if allowed:
        leave_cockpit(group, now)
    return [aircraft.leave_seat_result(0 if allowed else SKILL_RESTRICTED)]


def geton(summons, scope, group):
    actor, map_id, scene, _ = scope
    rid = group['aircraft']
    state = summons.c.active[2].store.state
    team = summons._online_team()
    lotus = summons.groups.get(aircraft.ROOT)
    if (state.powers[0][0] <= 0 or state.travel.get('pending') is not None or
            lotus is not None and lotus['boarded'] or
            team is not None and team.registry.lotus_guests.riding(team.lease, scope)):
        return [aircraft.geton_result(rid, SKILL_RESTRICTED)]
    if group['boarded']:
        return [aircraft.geton_result(rid, 0)]
    sample = summons.terrain.player_sample(scene, actor, map_id) if summons.terrain else None
    if sample is None or not aircraft.near(group, sample):
        return [aircraft.geton_result(rid, SKILL_RESTRICTED)]
    glider = group['glider']
    effects = []
    if is_lantern(group):
        entry = summons.c.active[0].entry_skills
        draft = entry.fresh_state(scope)
        mounted = draft['buffs'].get(str(actor), {}).get('11017')
        if mounted is not None and mounted['until'] > entry.clock():
            return [aircraft.geton_result(rid, SKILL_RESTRICTED)]
        try:
            serial = add_riding_buff(entry, draft, entry.serial, effects, glider)
        except ValueError:
            return [aircraft.geton_result(rid, SKILL_RESTRICTED)]
        entry.state, entry.scope, entry.serial = draft, scope, serial
        group['buff_serial'] = serial
    group['boarded'] = True
    return [aircraft.board(rid, actor, vehicle=glider.vehicle, seat=glider.owner_seat),
            *effects, aircraft.geton_result(rid, 0)]


def getoff(summons, group):
    if not group['boarded']:
        return []
    if is_carousel(group) and group['carousel_started'] is not None:
        return []
    if group['glider'].auto_board or group['glider'].config == KITE_CONFIG:
        return summons.clear_group(ROOT)
    team = summons._online_team()
    with team.registry.lock if team is not None else nullcontext():
        guests = team.registry.lotus_guests.close(team.lease, group) if team is not None else []
        group['boarded'] = False
        if group['seat'] is not None:
            leave_cockpit(group, summons.clock())
        effects = remove_riding_buff(group, summons.c.active[0].entry_skills)
    return [*guests, aircraft.getoff(group['aircraft'], group['scope'][0], vehicle=group['vehicle']), *effects]


def firework(summons, scope, packet):
    from native_fashion_summons import add_owned_buff

    try:
        position, slot = struct.unpack('>ii', request_body(aircraft.FIREWORK_REQUEST, packet))
    except (ValueError, struct.error):
        return []
    fail = aircraft.firework_result(position, slot, SKILL_RESTRICTED)
    out = poll(summons, scope)
    group = summons.groups.get(ROOT)
    entry = summons.c.active[0].entry_skills
    if (position != 0 or slot < 0 or not is_lantern(group) or not group['boarded']
            or group['scope'] != scope or riding_buff(group, entry) is None):
        return [*out, fail]
    cooldown = FIREWORK_COOLDOWNS.get(group['glider'].config)
    now = summons.clock()
    store = summons.c.active[2].store
    if cooldown is None or now < group.get('firework_at', 0) or store.state.travel.get('pending') is not None:
        return [*out, fail]

    trigger = lantern_material()['firework_trigger']
    operation, = trigger['callbacks']['LogicFunc']['frames'][0]['operations']
    buff, duration = (int(arg['value']) for arg in operation['arguments'][2:4])
    state = entry.fresh_state(scope)
    effects = []
    try:
        serial = add_owned_buff(entry, state, entry.serial, effects, trigger['id'], buff, duration, anchor=ROOT)
        store._commit(deepcopy(store.state))
    except (ValueError, OSError):
        return [*out, fail]
    entry.state, entry.serial = state, serial
    group['firework_at'] = now + cooldown
    notify = aircraft.firework_notify(group['aircraft'], scope[0], position, slot)
    team = summons._online_team()
    if team is not None:
        team.registry.lotus_guests.notify_riders(team.lease, group, notify)
    return [*out, *effects, aircraft.firework_result(position, slot, 0), notify]


def crane_ready(group, fields, now):
    action, mode, position, slot, target, target_slot, target_action = fields
    source = lantern_material()['crane_action']
    return (mode == 0 and position == action and action >= 0 and slot == source['slot']
            and not (target or target_slot or target_action) and group['boarded']
            and group['buff_serial'] is not None and now >= group.get('crane_at', 0))


def crane_feedback(group, actor, fields, now):
    group['crane_at'] = now + lantern_material()['crane_action']['cooldown_seconds']
    return aircraft.action_result(fields, 0), aircraft.action_notify(group['aircraft'], actor, fields)


def crane(summons, scope, group, fields):
    from native_fashion_summons import add_owned_buff

    source = lantern_material()['crane_action']
    fail = aircraft.action_result(fields, SKILL_RESTRICTED)
    team = summons._online_team()
    with team.registry.lock if team is not None else nullcontext():
        out = poll(summons, scope)
        entry = summons.c.active[0].entry_skills
        store = summons.c.active[2].store
        now = team.registry.clock() if team is not None else summons.clock()
        driver = riding_buff(group, entry)
        if (summons.groups.get(ROOT) is not group or not crane_ready(group, fields, now)
                or driver is None or driver['id'] != source['requires_buff']
                or store.state.travel.get('pending') is not None):
            return [*out, fail]

        state = entry.fresh_state(scope)
        effects = []
        try:
            serial = add_owned_buff(entry, state, entry.serial, effects, source['trigger'], source['buff'],
                                    source['duration_ms'], anchor=ROOT)
            store._commit(deepcopy(store.state))
        except (ValueError, OSError):
            return [*out, fail]
        entry.state, entry.serial = state, serial
        result, notify = crane_feedback(group, scope[0], fields, now)
        if team is not None:
            team.registry.lotus_guests.notify_riders(team.lease, group, notify)
        return [*out, *effects, result, notify]


def carousel_control(summons, scope, group, mid, packet):
    try:
        if request_body(mid, packet) != b'\x00':
            return []
    except ValueError:
        return []
    team = summons._online_team()
    with team.registry.lock if team is not None else nullcontext():
        out = poll(summons, scope)
        valid = is_carousel(group) and summons.groups.get(ROOT) is group and group['boarded']
        starting = mid == CAROUSEL_START
        if not valid or starting == (group['carousel_started'] is not None):
            return [*out, response(mid + 1, struct.pack('>I', SKILL_RESTRICTED))]
        now = summons.clock()
        group['carousel_started'] = now if starting else None
        out.append(response(mid + 1, struct.pack('>I', 0)))
        out.append(carousel_sync(group, started=group['carousel_started'], now=now))
        return out


def handle(summons, mid, packet):
    spell = int.from_bytes(packet[32:36], 'big') if mid == 0x172 and len(packet) >= 39 else None
    group = summons.groups.get(ROOT)
    if mid in (aircraft.TAKE_SEAT_REQUEST, aircraft.LEAVE_SEAT_REQUEST, DRIVE_REQUEST):
        scope = summons._scope()
        if scope is None or int.from_bytes(packet[16:24], 'big') != scope[0]:
            return []
        team = summons._online_team()
        store = summons.c.active[2].store
        ready = store.state.powers[0][0] > 0 and store.state.travel['pending'] is None
        if group is None or not group['boarded']:
            if team is not None:
                team._publish()
                packets = team.registry.lotus_guests.cockpit_request(team.lease, scope, mid, packet, ready=ready)
                if packets is not None:
                    return packets
            return [] if mid == DRIVE_REQUEST else None
        if mid != DRIVE_REQUEST and group['cockpit_slot'] is None:
            return None
        with team.registry.lock if team is not None else nullcontext():
            out = poll(summons, scope)
            valid = (ready and summons.groups.get(ROOT) is group and group['scope'] == scope
                     and group['boarded'] and group['leave_at'] is None)
            if team is not None:
                team.registry.lotus_guests.prune_cockpit(group)
            if mid != DRIVE_REQUEST:
                return [*out, *cockpit_control(group, mid, packet, valid=valid, now=summons.clock())]
            if valid and 'fuel_notice' not in group and not is_carousel(group) and (group['cockpit_slot'] is None or
                    group['seat'] is not None and group['guest_pilot'] is None):
                try:
                    out.append(drive(group, packet))
                except ValueError:
                    return out
            return out
    riding_requests = (aircraft.GETON_REQUEST, aircraft.GETOFF_REQUEST)
    if mid not in (*riding_requests, aircraft.FIREWORK_REQUEST, CAROUSEL_START, CAROUSEL_STOP) and spell not in CASTS | LEAVES | GALLOP_SPELLS | {ROOT}:
        return None
    if mid in riding_requests and group is None:
        return None
    scope = summons._scope()
    if scope is None or int.from_bytes(packet[16:24], 'big') != scope[0]:
        return []
    if mid == aircraft.FIREWORK_REQUEST:
        return firework(summons, scope, packet)
    if mid in (CAROUSEL_START, CAROUSEL_STOP):
        return carousel_control(summons, scope, group, mid, packet)
    if mid == aircraft.GETON_REQUEST:
        try:
            if request_body(mid, packet) != struct.pack('>Q', group['aircraft']):
                return None
        except ValueError:
            return []
        out = poll(summons, scope)
        if ROOT not in summons.groups:
            return [*out, aircraft.geton_result(group['aircraft'], SKILL_RESTRICTED)]
        return [*out, *geton(summons, scope, group)]
    if mid == aircraft.GETOFF_REQUEST:
        try:
            if request_body(mid, packet) != b'\x00' or group['scope'] != scope:
                return []
        except ValueError:
            return []
        if not group['boarded']:
            return None
        return getoff(summons, group)

    flow = int.from_bytes(packet[36:38], 'big')
    key = scope, spell, flow
    if key in summons.seen or summons.pending is not None and summons.pending['key'] == key:
        return []
    out = []
    try:
        request = decode_cast_request(packet)
        if spell == ROOT or spell in SUMMONS or spell in BOOK_GLIDERS:
            shared_binding(summons, scope[0], spell)
        if spell in LEAVES:
            if group is None or not group['boarded']:
                team = summons._online_team()
                packets = (team.registry.lotus_guests.glider_leave(team.lease, scope, spell)
                           if team is not None else None)
                if packets is None:
                    if group is None:
                        return None
                    raise ValueError('当前没有对应的已登乘载具')
                out.extend(packets)
            elif group['scope'] != scope or spell not in (*group['glider'].leave_skills, VEHICLE_OFF):
                raise ValueError('当前没有对应的已登乘载具')
            elif spell == VEHICLE_OFF:
                out.extend(getoff(summons, group))
            elif group['leave_at'] is None:
                group['leave_at'] = summons.clock() + group['glider'].leave_delay
            out.append(build_cast_visual_probe(spell, scope[0], flow, routine=1))
        elif spell in GALLOP_SPELLS:
            out.extend(cast_gallop(summons, scope, request))
        elif spell == SNOWBALL_STOP:
            out.extend(stop_snowball(summons, scope, request))
        elif spell == TRAIN_JOIN:
            raise ValueError('当前场景尚未建立木飞虹联乘')
        elif spell == SWORD_BOOST:
            out.extend(poll(summons,scope))
            out.extend(boost(summons,scope,summons.groups.get(ROOT),request))
        elif spell in BOOK_GLIDERS:
            if spell not in summons.c.profile['_literal_book_skills']:
                raise ValueError('尚未学习'+BOOK_NAMES[spell])
            out.extend(poll(summons, scope))
            out.extend(spawn(summons, scope, request, BOOK_GLIDERS[spell]))
        else:
            glider = equipped(summons.c)
            if glider is None:
                raise ValueError('请装备对应的赏玩载具')
            if spell != ROOT and spell not in permit_skills(glider):
                entry = summons.c.active[0].entry_skills
                bamboo = spell in BAMBOO_ACTIONS and glider is GROUND_RIDES[BAMBOO_FASHION]
                if not bamboo and not (isinstance(glider, GroundRide) and spell in dict(glider.speed_actions)
                                       and entry.scope == scope and entry.handles(spell)):
                    raise ValueError('请装备并骑乘对应的赏玩载具')
            out.extend(poll(summons, scope))
            if glider is SNOWBALL:
                entry = summons.c.active[0].entry_skills
                if (snowball_state(entry, scope, SNOWBALL_PREPARATION) is not None
                        or snowball_state(entry, scope, SNOWBALL_ROLL) is not None):
                    raise ValueError('雪球已在准备或滚动中')
                summons.queue_snowball(scope, request, key)
                return out
            out.extend(spawn(summons, scope, request, glider))
    except OSError:
        if spell in GALLOP_SPELLS:
            reason = '暂时无法完成疾驰，请重试'
        else:
            reason = '暂时无法完成载具动作，请重试' if spell in BOOK_GLIDERS or spell == SWORD_BOOST else '暂时无法完成赏玩，请重试'
        return [*out, *summons._reject(spell, flow, reason)]
    except ValueError as error:
        return [*out, *summons._reject(spell, flow, error)]
    summons.seen[key] = True
    if len(summons.seen) > 256:
        summons.seen.pop(next(iter(summons.seen)))
    return out
