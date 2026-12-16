"""The five original construction phases at 工部女史 and their deed mail."""

from copy import deepcopy
from functools import cache
from hashlib import sha256
import json
from pathlib import Path
from random import SystemRandom
import struct

from housing_deed_item import HOUSE_BY_DEED, SUBTYPE, validate_item
from native_items import NormalItem
from skill_protocol import response


HOUSE_LIST_REPLY = 0x6C62
HOUSE_SYNC = 0x6C63
HOUSE_DONE = 0x6C65
COMPLETE = 1
BUILDING = 2
PHASES = 5
SAVE_VERSION = 235
LAND_BUILD_SAVE_VERSION = 246
MAIL_PREFIX = 0x7e << 48
MAX_TIME = 2**31 - 1


@cache
def rows():
    source = Path(__file__).with_name('static') / 'mall/house_construction_phase_wire_and_sources_20261120.json'
    return {int(tid): row for tid, row in json.loads(source.read_bytes())['house_rows'].items()}


def initial():
    return {'active': None, 'mail': {}}


def phase(project):
    return rows()[project['house']]['phases'][project['level']]


def phase_seconds(project):
    seconds = phase(project)['seconds']
    if 'land' in project:
        reduction = rows()[project['house']]['own_land_speed_up_ratio']
        seconds -= seconds * reduction // 100
    return seconds


def due(project):
    return project['started'] + phase_seconds(project) - project['speedup']


def validate(saved, guids):
    if (type(saved) is not dict or saved.keys() - {'bath_rewards', 'bookshelf', 'dresser_unlocks'} != {'active', 'mail'}
            or type(saved['mail']) is not dict):
        raise ValueError('房屋建造存档无效')
    if 'bath_rewards' in saved:
        from housing_legacy_bath import validate_usage
        validate_usage(saved['bath_rewards'])
    if 'bookshelf' in saved:
        from housing_legacy_bookshelf import validate as validate_bookshelf
        validate_bookshelf(saved['bookshelf'])
    if 'dresser_unlocks' in saved:
        from housing_legacy_dresser import validate as validate_dresser
        validate_dresser(saved['dresser_unlocks'])
    project = saved['active']
    if project is not None:
        if (type(project) is not dict or project.keys() - {'land'} != {'rid', 'house', 'level', 'started', 'speedup'}
                or any(type(value) is not int for value in project.values())
                or not 0 < project['rid'] < 2**64
                or project['house'] not in rows() or not 0 <= project['level'] < PHASES
                or not 0 <= project['started'] <= MAX_TIME):
            raise ValueError('房屋建造进度无效')
        if 'land' in project:
            from housing_deed_placement import HOUSE_SIZE
            from housing_land_directory import parcels

            lot = parcels().get(project['land'])
            if lot is None or lot[2] != HOUSE_SIZE[rows()[project['house']]['house_kind']]:
                raise ValueError('建造地皮与房屋大小不符')
        if (project['started'] and (project['speedup'] not in (0, phase(project)['speedup_seconds'])
                                   or due(project) > MAX_TIME)
                or not project['started'] and (not project['level'] or project['speedup'])):
            raise ValueError('房屋建造计时无效')
    for key, mail in saved['mail'].items():
        if (type(mail) is not dict or mail.keys() != {'guid', 'house', 'grade', 'sent', 'read_at', 'claimed'}
                or type(mail['claimed']) is not bool
                or any(type(mail[k]) is not int for k in ('guid', 'house', 'grade', 'sent', 'read_at'))
                or mail['house'] not in rows() or not 1 <= mail['grade'] <= 6
                or not 0 < mail['guid'] < 2**64 - 1 or key != f'{mail_id(mail["guid"]):016x}'
                or not 0 < mail['sent'] <= MAX_TIME
                or not (mail['sent'] <= mail['read_at'] <= MAX_TIME or mail['read_at'] == 0)
                or mail['claimed'] and not mail['read_at']):
            raise ValueError('房契邮件存档无效')
        if not mail['claimed']:
            if mail['guid'] in guids:
                raise ValueError('房契邮件道具编号重复')
            guids.add(mail['guid'])


def house_info(actor, project, *, grade=0, land=None, decor=0, furniture=bytes(4)):
    land = project.get('land', 0) if land is None else land
    status = COMPLETE if project['level'] == PHASES else BUILDING if project['started'] else 0
    seconds = phase_seconds(project) if status == BUILDING else 0
    return struct.pack('>QiQQ7i', project['rid'], project['house'], land, actor, project['level'], status,
                       grade, decor, project['started'], seconds, project['speedup']) + furniture + bytes(29)


def _actor_house_list(store, estate, project):
    from housing_deed_placement import owned_house_packets

    records = owned_house_packets(store, estate)
    if project is not None:
        records.append(house_info(store.actor, project))
    return struct.pack('>i', len(records)) + b''.join(records)


def query(mall, target, scope, *, scene_map=None, world=None):
    from housing_land_auction import world_state

    store = mall.store
    if scope not in (0, 1) or scope == 0 and target != store.actor:
        return []
    packets = poll(mall, scene_map=scene_map, world=world)
    estate = world_state(store)
    project = store.state.legacy_house['active']
    if scope == 0:
        listing = _actor_house_list(store, estate, project)
    else:
        from housing_deed_placement import owned_house_packets

        records = owned_house_packets(store, estate, rid=target)
        if project is not None and project['rid'] == target:
            records.append(house_info(store.actor, project))
        listing = struct.pack('>i', len(records)) + b''.join(records)
    reply = response(HOUSE_LIST_REPLY, bytes(4) + listing + struct.pack('>i', scope))
    return [*packets, reply]


def mail_id(guid):
    return MAIL_PREFIX | (guid & ((1 << 48) - 1))


def deed(mail):
    item = NormalItem(rows()[mail['house']]['deed'], mail['guid'], 1, 0, subtype=SUBTYPE,
                      house_deed=dict(house_tid=mail['house'], fs_level=mail['grade'],
                                      created_at=mail['sent'], forbid_seconds=0))
    validate_item(item)
    return item


def mail_rows(store):
    for key, record in store.state.legacy_house['mail'].items():
        name = rows()[record['house']]['name']
        yield dict(record, id=int(key, 16), sender='工部女史', title='房屋建造完成',
                   text=f'您委托建造的{name}已完工，请领取附件中的房契。', expires=MAX_TIME,
                   exact_attachments=() if record['claimed'] else (deed(record),), house_deed_mail=key)


def attachment_guids(state):
    return {entry['guid'] for entry in state.legacy_house['mail'].values() if not entry['claimed']}


def claim(store, proposed, record):
    from family_warehouse import place_reward
    from native_purchase_store import PurchaseError

    if not place_reward(proposed, deed(record), store.policies):
        raise PurchaseError('Bag is full')
    record['claimed'] = True


def poll(mall, *, scene_map=None, world=None):
    from housing_land_auction import world_state
    from native_purchase_store import PurchaseError, purchase_save_guard, transaction_lock

    store = mall.store
    now = int(store.wall_clock())
    if not (project := store.state.legacy_house['active']) or not project['started'] or due(project) > now:
        return []
    try:
        with transaction_lock(store), purchase_save_guard:
            project = store.state.legacy_house['active']
            if not project or not project['started'] or due(project) > now:
                return []
            estate = world_state(store)
            store.assert_current_save()
            proposed = deepcopy(store.state)
            advanced = dict(project, level=project['level'] + 1, started=0, speedup=0)
            if advanced['level'] < PHASES:
                proposed.legacy_house['active'] = advanced
                packets = [response(HOUSE_SYNC, _actor_house_list(store, estate, advanced))]
            else:
                recipe = rows()[project['house']]
                roll = SystemRandom().randrange(1000)
                for grade, name in enumerate('sabcde', start=1):
                    roll -= recipe['base_fs_per_thousand'][name]
                    if roll < 0:
                        break
                proposed.legacy_house['active'] = None
                if 'land' in project:
                    return _finish_on_land(mall, proposed, estate, advanced, grade, scene_map, world)
                from family_drunk_mail_protocol import new_mail

                guid = store.allocate_guid(proposed, store.inventory_guids(proposed))
                record = dict(guid=guid, house=project['house'], grade=grade, sent=due(project), read_at=0, claimed=False)
                if HOUSE_BY_DEED[recipe['deed']] != project['house']:
                    raise ValueError('原房型与房契模板不一致')
                proposed.legacy_house['mail'][f'{mail_id(guid):016x}'] = record
                packets = [response(HOUSE_SYNC, _actor_house_list(store, estate, None)),
                           response(HOUSE_DONE, house_info(store.actor, advanced, grade=grade)), new_mail()]
            store._commit(proposed)
    except (PurchaseError, OSError) as error:
        mall.emit('legacy_house_settlement_retry', actor=store.actor, reason=str(error))
        return []
    return packets


def _finish_on_land(mall, proposed, estate, project, grade, scene_map, world):
    from housing_deed_placement import vacant_owned_land_error
    from housing_legacy_scene import placement_packets
    from native_purchase_store import FamilySavePending, PurchaseError, commit_family_saves

    store = mall.store
    land = project['land']
    if vacant_owned_land_error(estate, store.actor, land):
        raise PurchaseError('建造地皮缺少空置的权属记录')
    house = [project['rid'], project['house'], grade]
    estate['houses'][str(land)] = house
    from achievement_events import record
    record(proposed, 206)
    packets = [response(HOUSE_SYNC, _actor_house_list(store, estate, None)),
               response(HOUSE_DONE, house_info(store.actor, project, grade=grade))]
    try:
        commit_family_saves(store.path.parent, [(store, proposed)], estate_state=estate)
    except FamilySavePending:
        mall.emit('legacy_house_build_journal_pending', actor=store.actor, land=land)
    return packets + placement_packets(scene_map, land, house, store.actor, world=world)


def new_project(store, proposed, house, *, land=0):
    serial = store.allocate_guid(proposed, store.inventory_guids(proposed))
    rid = (0x6c << 48) | int.from_bytes(sha256(f'{store.actor}:{serial}'.encode()).digest()[:6], 'big')
    project = dict(rid=rid, house=house, level=0, started=0, speedup=0)
    if land:
        project['land'] = land
    return project
