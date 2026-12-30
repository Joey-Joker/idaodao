"""Connect owned summon orders and native responses to online role sessions."""

from copy import deepcopy
from dataclasses import asdict, replace
from functools import cache
from hashlib import sha256
from pathlib import Path
import xml.etree.ElementTree as xml

import family_union
from native_family import HOME_MAP, active_home
from native_items import NormalItem, build_result, build_used, decode_use
from native_purchase_store import MAX_RECEIPTS, Offer, PurchaseError, transaction_lock
from native_raid_team import RaidTeam, TeamRejected
from native_rally_invites import ACTOR_CALLING, DEAD, IN_PLANE, NOT_EXIST, NOT_SAME_ALLIANCE, NOT_SAME_FAMILY
from native_rally_invites import NOT_SAME_INSTANCE, RallyRejected
import native_rally_protocol as wire
from native_social import _membership_key, _union_roster, _world
from native_system_chat import build_system_chat

RULES = {wire.GUILD: (150, 30, 180), wire.GUILD_UNION: (300, 180, 300)}
TYPES = {item: kind for kind, item in wire.ITEMS_BY_TYPE.items()}
GUILD_CALL_DUTIES = frozenset((1, 2, 12, 13))  # Original FamilyAuthTable bCall rows.
BLOCKED_MAPS = frozenset((10015, 801002, 402002, 403002, 800401, 405002, 406002, 407002,
                         409002, 410002, 411002, 412002, 413002))
USE_REJECTED = -120008


@cache
def union_call_duties():
    path = Path(__file__).resolve().parent / 'static/social/family_union_auth_table.xml'
    root = xml.fromstring(path.read_text(encoding='utf-8').replace('[XlsProp]', 'XlsProp'))
    return frozenset(int(row.attrib['nDutyID']) for row in root.iter('m_FamilyUnionAuth')
                     if row.get('bCall') == '1')


def _roster(coordinator, call_type):
    social = coordinator.social
    store = social.mall.store
    actors, families = _world(social.root, current_role=social.role, current_social=store.state.social)
    actor = social.actor
    for family in families.values():
        member = next((member for member in family['members'] if member['id'] == actor), None)
        if member is not None:
            break
    else:
        return 0, {}, False
    if call_type == wire.GUILD:
        keys = {row['id']: (family['id'], *_membership_key(actors[row['id']], family['id'], row['joined_at']))
                for row in family['members']}
        return family['id'], keys, member['duty'] in GUILD_CALL_DUTIES
    records, belonging = family_union.project(actors, families)
    group = belonging.get(family['id'])
    if group is None:
        return 0, {}, False
    _, record, members = records[group]
    people, duties, _, _ = _union_roster(actors, record, members)
    duty = duties.get(actor)
    keys = {rid: (guild['id'], *_membership_key(actors[rid], guild['id'], row['joined_at']))
            for rid, (guild, row) in people.items()}
    # The original bCall table covers the default ranks. Custom masks need their wire bit mapped.
    custom = str(duty) in record.get('governance', {}).get('auth', {})
    return group, keys, not custom and duty in union_call_duties()


def _ready(coordinator):
    mall = coordinator.active[2]
    if not coordinator.scene_ready or mall.store.state.travel['pending']:
        raise RallyRejected(ACTOR_CALLING, '请等待当前地图加载完成。')
    if mall.store.state.powers[0][0] <= 0:
        raise RallyRejected(DEAD, '死亡状态不可传送。')
    if coordinator.travel.location['map_id'] in BLOCKED_MAPS:
        raise RallyRejected(NOT_EXIST, '该活动地图不可使用召集传送。')
    combat = coordinator.player_combat
    if combat is not None and combat.lease.token in combat.manager.relations.members:
        raise RallyRejected(NOT_EXIST, '当前战斗中不可使用召集传送。')
    entry = coordinator.active[0].entry_skills
    if entry is not None and entry.state is not None:
        from native_career_public_combat import value
        scope = mall.actor, coordinator.travel.location['map_id'], coordinator.npcs.scene, coordinator.instance_id
        if value(entry, scope, entry.clock()):
            raise RallyRejected(NOT_EXIST, '当前战斗中不可使用召集传送。')


def sync_cooldown(store):
    now = store.mono_clock()
    wall = store.wall_clock()
    rows = [(0, 0)] * 5
    for kind, item in wire.ITEMS_BY_TYPE.items():
        duration = RULES[kind][2]
        remaining = store.state.gift_ready_at.get(item, 0) - now
        if remaining > 0:
            rows[kind] = (int(wall + remaining - duration), duration)
    return [wire.cooldown_info(rows)] if any(time for time, _ in rows) else []


def use_owned(coordinator, inner):
    team = coordinator.team
    if type(team) is not RaidTeam or len(inner) < 29 or inner[28] not in (3, 7, 8):
        return None
    social = coordinator.social
    mall = coordinator.active[2]
    store = mall.store
    if int.from_bytes(inner[16:24], 'big') != mall.actor:
        return None
    request = decode_use(inner)
    token = f'rally.{coordinator.session_nonce}.{sha256(inner).hexdigest()}'
    with social.lock, transaction_lock(store):
        previous = store.state.receipts.get(token)
        item = mall.items.bag.items.get((request['container'], request['position']))
        if previous is None and (type(item) is not NormalItem or item.template_id not in TYPES):
            return None
        if previous is not None:
            line, = store._receipt_lines(previous)
            tid = line['template_id']
            return [*mall.snapshot_packets(), *sync_cooldown(store),
                    build_result(request['action'], 0, tid, request['callback'])]
        tid = item.template_id
        call_type = TYPES[tid]
        maximum, duration, cooldown = RULES[call_type]
        try:
            store.assert_current_save()
            if (request['action'] != 3 or request['container'] != 2 or request['target_type']
                    or any(request['target']) or request['batch'] not in (0, 1)
                    or request['reward'] or request['slots'] or request['amounts']):
                raise ValueError('召集令须在背包内单个使用。')
            if coordinator.role['level'] < 60:
                raise ValueError('角色达到60级才能使用召集令。')
            _ready(coordinator)
            group, member_ids, can_call = _roster(coordinator, call_type)
            if not can_call:
                raise ValueError('当前职位没有召集权限。')
            if coordinator.instances.context is not None and (
                    call_type != wire.GUILD or active_home(coordinator) != group):
                raise RallyRejected(IN_PLANE, '当前位面尚不能使用召集令。')
            now = store.mono_clock()
            if now < store.state.gift_ready_at.get(tid, 0):
                raise ValueError('召集令尚在冷却中。')
            if len(store.state.receipts) >= MAX_RECEIPTS:
                raise ValueError('道具回执已满，召集令未消耗。')
            draft = deepcopy(store.state)
            draft.items.remove(item)
            if item.count > 1:
                draft.items.append(replace(item, count=item.count - 1))
            bound = int(bool(item.flags & 1))
            marker = Offer(f'rally.{tid}', tid, 1, 'points', 0, bound)
            draft.receipts[token] = {'lines': [dict(asdict(marker), quantity=1)]}
            draft.gift_ready_at[tid] = now + cooldown
            inventory = mall.snapshot_packets(draft)
            team.refresh_effects()
            team.registry.rally_invites.start(team.lease, call_type, group, member_ids,
                coordinator.travel.current_location(), duration=duration, maximum=maximum,
                subtype=int(call_type == wire.GUILD_UNION), subtype_data=0,
                reject_in_battle=1, commit=lambda: store._commit(draft))
            mall._restore()
        except (OSError, ValueError) as error:
            message = str(error) if isinstance(error, ValueError) else '召集令暂时无法保存。'
            return [wire.item_use_result(USE_REJECTED, tid, call_type, maximum, duration),
                    build_system_chat(message, server_time=int(store.wall_clock())),
                    build_result(request['action'], USE_REJECTED, tid, request['callback'])]
        return [*inventory, build_used(tid, 1, bound), *sync_cooldown(store),
                wire.item_use_result(0, tid, call_type, maximum, duration),
                build_result(request['action'], 0, tid, request['callback'])]


def accept(coordinator, inner):
    team = coordinator.team
    if type(team) is not RaidTeam:
        return []
    store = coordinator.active[2].store
    try:
        request = wire.decode_transport_request(inner, team.actor)
    except ValueError:
        return []
    call_type, group, item = request['call_type'], request['group'], request['item']
    try:
        with coordinator.social.lock, transaction_lock(store):
            store.assert_current_save()
            own_group, members, _ = _roster(coordinator, call_type)
            if group != own_group:
                raise RallyRejected(NOT_SAME_FAMILY if call_type == wire.GUILD else NOT_SAME_ALLIANCE,
                                    '当前角色与邀请已不属于同一帮派或联盟。')
            team.refresh_effects()

            def transfer(target, instance, token):
                _ready(coordinator)
                context = coordinator.instances.context
                if call_type == wire.GUILD and target['map_id'] == HOME_MAP and instance == group:
                    if context is not None and active_home(coordinator) != group:
                        raise RallyRejected(NOT_SAME_INSTANCE, '请先离开当前位面。')
                    return coordinator.instances.rally_family_home(target, group, token)
                if instance or context is not None:
                    raise RallyRejected(NOT_SAME_INSTANCE, '当前位面与召集目标不符。')
                return coordinator.travel.story_transfer(item, target, token=token)

            return team.registry.rally_invites.accept(team.lease, request, members, transfer)
    except RallyRejected as error:
        return [wire.transport_result(error.code, call_type, group, item)]
    except (OSError, PurchaseError, TeamRejected):
        return [wire.transport_result(NOT_EXIST, call_type, group, item)]


def settle(coordinator):
    team = coordinator.team
    if type(team) is not RaidTeam:
        return
    progress = coordinator.active[2].store.state.travel
    team.registry.rally_invites.settle(team.lease, progress['history'])
