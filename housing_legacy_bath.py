"""Old-estate soaking actions and weekly cultivation rewards."""

from copy import deepcopy
from dataclasses import dataclass
from functools import cache
from hashlib import sha256
import json
from math import hypot, isfinite
from pathlib import Path
from random import SystemRandom
import struct

import housing_legacy_dresser as dresser
from housing_land_directory import parcels
from jingmai_protocol import build_xiuwei_sync
from skill_protocol import request_body, response
from weekly_calendar_state import week_start


ENTER_START, ENTER_END, LEAVE_START, LEAVE_END = 0x6C7B, 0x6C7F, 0x6C83, 0x6C87
ACTIONS = (ENTER_START, ENTER_END, LEAVE_START, LEAVE_END)
EXEC, EXEC_REPLY, QUERY, QUERY_REPLY, REWARD = range(0x6C99, 0x6C9E)
REQUESTS = (*ACTIONS, EXEC, QUERY)
TEMPLATE = 221107
LIMIT_REACHED = -190262
NEED_SOAK = -190263
DISTANCE = -190221
WRONG_PHASE = -190223
NOT_FOUND = -190232
NOT_OWNER = -190235
XIUWEI_FULL = -120008
SOURCE = Path(__file__).with_name('static') / 'mall/legacy_wood_basin_original_20261121.json'
SOURCE_SHA256 = '4890aa4101fd145577d50d4ae6ee36154a34fc3015570d45e731fc0b500a5d47'
_POSE = struct.Struct('>QQiiiiBf')
_EXEC = struct.Struct('>QiiiB')
_EXEC_REPLY = struct.Struct('>iQiiiiBiB')
_QUERY_REPLY = struct.Struct('>iQiiii9x')
_REWARD_ROW = struct.Struct('>5i')


@cache
def original():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SOURCE_SHA256:
        raise ValueError('原家园木盆奖励表发生变化')
    return json.loads(raw)


def validate_usage(value):
    if (type(value) is not dict or value.keys() != {'week', 'count'}
            or type(value['week']) is not int or not 0 < value['week'] < 2**31
            or week_start(value['week']) != value['week']
            or type(value['count']) is not int or not 1 <= value['count'] <= original()['max_weekly']):
        raise ValueError('旧家园泡澡领取次数存档无效')


@dataclass
class FurnitureSeat:
    scene: str
    pose: tuple
    grant: str
    radius: int
    phase: int = ENTER_START
    started: int = 0
    monotonic_start: float = 0


def _action_result(actor, mid, body, error=0, *, notify=False):
    result = struct.pack('>i', error)
    packets = [response(mid+1, result + body)]
    if not error and notify:
        broadcast = struct.pack('>Q', actor) + (result if mid != ENTER_START else b'') + body
        packets.append(response(mid+2, broadcast))
    return packets


def _query(rid, error=0, grade=0, start=0, count=0):
    return response(QUERY_REPLY, _QUERY_REPLY.pack(error, rid, TEMPLATE, grade, start, count))


def _result(rid, error, grade=0, size=0, *, owner=True):
    return response(EXEC_REPLY, _EXEC_REPLY.pack(error, rid, TEMPLATE, 1, 1, grade, int(owner and not error), size,
                                                 int(not error)))


def _awards(grade, size, rng, *, owner=True):
    src = original()
    rows = [(0, src['reward_rows_by_wind_rating'][(grade or 6)-1])]
    if owner:
        rows.append((1, src['owner_reward_row']))
    if size in (2, 3):
        rows.append((2, src['medium_reward_row'] if size == 2 else src['large_reward_row']))
    rows.append((3, src['public_land_reward_row']))
    awards = []
    for reason, index in rows:
        amount, double = src['reward_rows'][str(index)]
        multiplier = 2 if double and rng.randrange(10000) < double else 1
        awards.append((reason, multiplier, amount))
    body = struct.pack('>i', len(awards)) + b''.join(
        _REWARD_ROW.pack(reason, 1, multiplier, 1, amount) for reason, multiplier, amount in awards)
    return sum(multiplier*amount for _, multiplier, amount in awards), response(REWARD, body)


class Bath:
    def __init__(self):
        self.current = None
        self.random = SystemRandom()
        self.dresser_delivery = None

    @staticmethod
    def _near(session, pose, radius):
        location = session.travel.current_location()
        return location['layer'] == pose[6] and hypot(location['x']-pose[3], location['y']-pose[4]) <= radius

    def observe(self, session):
        if self.current and (self.current.scene != session.npcs.scene
                or session.active[2].store.state.powers[0][0] <= 0
                or self.current.phase == ENTER_END and not self._near(session, self.current.pose, self.current.radius)):
            self.current = None

    def clear(self):
        self.current = None

    def detached(self, rid):
        if self.current and self.current.pose[1] == rid:
            self.clear()

    def poll_dresser(self, session):
        from native_purchase_store import RoleEditPending
        from native_role_store import load_roles

        if self.dresser_delivery is None:
            return []
        expected, reply = self.dresser_delivery
        try:
            roles = load_roles(session.roles.store) or ()
        except RoleEditPending:
            return []
        self.dresser_delivery = None
        updated = next((role for role in roles if role['actor_id'] == expected['actor_id']), None)
        if updated is None or updated.get('face_request') != expected['face_request']:
            return []
        return dresser.publish_apply(session, updated, reply)

    def handle(self, session, mid, inner):
        from housing_land_auction import world_state
        from housing_legacy_furnishings import furniture_rid
        from housing_legacy_permissions import FURNITURE, NO_PERMISSION, grant_token
        from housing_legacy_scene import public_map
        from native_purchase_store import purchase_save_guard, transaction_lock

        mall = session.active[2]
        store = mall.store
        if int.from_bytes(inner[16:24], 'big') != store.actor:
            return []
        dresser_reply = None
        try:
            body = request_body(mid, inner)
            if mid in ACTIONS:
                pose = _POSE.unpack(body)
                house_rid, rid, point = pose[:3]
                if point not in original()['action_ids'] or not isfinite(pose[7]):
                    return []
            elif mid == EXEC:
                if len(body) == _EXEC.size:
                    rid, template, func, kind, unused = _EXEC.unpack(body)
                    if (template, func, kind, unused) != (TEMPLATE, 1, 1, 0):
                        return []
                elif len(body) == dresser.APPLY_BODY_SIZE:
                    rid, makeup = dresser.decode_apply(body)
                    dresser_reply = dresser.apply_reply
                else:
                    rid, accessory, category = dresser.decode_unlock(body)
                    dresser_reply = lambda furniture, error: dresser.unlock_reply(furniture, accessory, error)
            else:
                rid, = struct.unpack('>Q', body)
        except (ValueError, struct.error):
            return []

        with transaction_lock(store), purchase_save_guard:
            world = world_state(store)
            selection = None
            if mid == EXEC:
                allowed_templates = (dresser.TEMPLATE if dresser_reply is not None else TEMPLATE,)
            else:
                allowed_templates = (TEMPLATE, dresser.TEMPLATE)
            if world:
                for key, rows in world.get('furnishings', {}).items():
                    house = world['houses'][key]
                    found = next((tid for tid, guid, _ in rows.values()
                                  if tid in allowed_templates and furniture_rid(house[0], guid) == rid), None)
                    if found is not None:
                        selection = int(key), house, world['lots'][key][0], found
                        break
            if selection is None:
                if dresser_reply is not None:
                    return [dresser_reply(rid, NOT_FOUND)]
                return self._failure(store.actor, mid, body, rid, NOT_FOUND)
            parcel, house, owner, tid = selection
            is_dresser = tid == dresser.TEMPLATE

            def fail(error):
                if dresser_reply is not None:
                    return [dresser_reply(rid, error)]
                if is_dresser and mid == QUERY:
                    return [dresser.query_reply(rid, error=error)]
                return self._failure(store.actor, mid, body, rid, error)

            ground, plane, size = parcels()[parcel]
            if ground != public_map(session) or plane:
                return fail(NOT_OWNER)
            own_house = owner == store.actor
            grant = '' if own_house else grant_token(world, parcel, FURNITURE, store.actor)
            if grant is None and mid not in (LEAVE_START, LEAVE_END):
                return fail(NO_PERMISSION)
            if mid in ACTIONS:
                if house_rid != house[0] or store.state.powers[0][0] <= 0:
                    return fail(NOT_OWNER)
                if point not in ((dresser.ACTION_POINT,) if is_dresser else original()['action_ids']):
                    return []
                return self._action(session, store, mid, pose, body, grant, dresser.RADIUS if is_dresser else 300)
            current = self.current
            active = (current and current.scene == session.npcs.scene and current.pose[1] == rid
                      and current.grant == grant and current.phase == ENTER_END
                      and self._near(session, current.pose, current.radius)
                      and store.state.powers[0][0] > 0)
            if is_dresser:
                if not active:
                    return fail(WRONG_PHASE)
                if dresser_reply is dresser.apply_reply:
                    return dresser.apply(session, inner, rid, makeup, house[2], own_house, size)
                if dresser_reply is not None:
                    return dresser.unlock(mall, rid, accessory, category, house[2], own_house, size)
                unlocked = store.state.legacy_house.get('dresser_unlocks', ())
                return [dresser.query_reply(rid, house[2], actor=store.actor, unlocked=unlocked)]

            week = week_start(int(store.wall_clock()))
            usage = store.state.legacy_house.get('bath_rewards')
            count = usage['count'] if usage and usage['week'] >= week else 0
            if mid == QUERY:
                return [_query(rid, grade=house[2], start=current.started if active else 0, count=count)]
            if count >= original()['max_weekly']:
                return [_result(rid, LIMIT_REACHED)]
            if not active or store.mono_clock() - current.monotonic_start < original()['hold_seconds']:
                return [_result(rid, NEED_SOAK)]
            if usage:
                week = max(week, usage['week'])
            return self._claim(mall, rid, house[2], size, week, count, owner=own_house)

    @staticmethod
    def _failure(actor, mid, body, rid, error):
        if mid in ACTIONS:
            return _action_result(actor, mid, body, error)
        return [_query(rid, error=error)] if mid == QUERY else [_result(rid, error)]

    def _action(self, session, store, mid, pose, body, grant, radius):
        current = self.current
        if current and (current.scene != session.npcs.scene or current.pose[:3] != pose[:3]):
            current = None
        if current and mid in (ENTER_START, ENTER_END) and current.grant != grant:
            current = None
        if current and current.phase == mid:
            return _action_result(store.actor, mid, body)
        if mid == ENTER_START:
            self.current = FurnitureSeat(session.npcs.scene, pose, grant, radius)
        elif mid == ENTER_END and current and current.phase == ENTER_START:
            if not self._near(session, pose, radius):
                return _action_result(store.actor, mid, body, DISTANCE)
            current.pose = pose
            current.phase = ENTER_END
            current.started = int(store.wall_clock())
            current.monotonic_start = store.mono_clock()
        elif mid == LEAVE_START and current and current.phase in (ENTER_START, ENTER_END):
            current.phase = LEAVE_START
        elif mid == LEAVE_END and current and current.phase == LEAVE_START:
            self.current = None
        else:
            return _action_result(store.actor, mid, body, WRONG_PHASE)
        return _action_result(store.actor, mid, body, notify=True)

    def _claim(self, mall, rid, grade, size, week, count, *, owner):
        from family_salary_rewards import xiuwei_max
        from housing_land_auction import SAVE_FAILED
        from native_purchase_store import PurchaseError
        from native_system_chat import build_system_chat

        store = mall.store
        now = int(store.wall_clock())
        mono = store.mono_clock()
        draft = deepcopy(store.state)
        amount, notice = _awards(grade, size, self.random, owner=owner)
        balance = draft.wallets.get('xiuwei', 0) + amount
        if balance > xiuwei_max(mall.role['level']):
            return [_result(rid, XIUWEI_FULL), build_system_chat('空余修为不足，奖励次数已保留。', server_time=now)]
        draft.wallets['xiuwei'] = balance
        draft.legacy_house['bath_rewards'] = dict(week=week, count=count+1)
        try:
            store._commit(draft)
        except (OSError, PurchaseError) as error:
            mall.emit('legacy_bath_reward_save_failed', actor=store.actor, furniture=rid, reason=str(error))
            return [_result(rid, SAVE_FAILED)]
        self.current.started = now
        self.current.monotonic_start = mono
        return [_result(rid, 0, grade, size, owner=owner), notice, build_xiuwei_sync(balance),
                _query(rid, grade=grade, start=now, count=count+1)]
