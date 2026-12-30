"""原生成就统一领取、等级奖励和条件同步。"""
from copy import deepcopy
import hashlib
import struct
import time

from achievement_catalog import SHENGYUAN_ID, catalog, event_requirements
from achievement_progress import (Conditions, MONEY, completed, levels, level_table, time_window_contains,
                                  totals)
from achievement_state import ensure, record_login
from achievement_protocol import (BATCH_COMPLETE_REQ, COMPLETE_REQ, MAX_REFRESH, build_initial,
    build_achievement_complete, build_batch_complete, build_charm_sync, build_compare,
    build_level_reward, build_requirement_refresh, build_requirement_value, build_worldwide, decode_completion)
from native_purchase_store import Offer, PurchaseError, MAX_MONEY, transaction_lock
from skill_protocol import request_body

REQUESTS = {COMPLETE_REQ, BATCH_COMPLETE_REQ, 0x1D6F, 0x1D72, 0x1D75}
REJECTED = -120008


def initial_packets(state, role, *, gongli=None, zhanli=None, attributes=None, family_level=None,
                    family_union_status=None, other=None, now=0, game_hour=None, condition_values=None,
                    ready_conditions=None):
    from wardrobe_achievements import role_charm
    conditions = Conditions(state, role, gongli=gongli, zhanli=zhanli, attributes=attributes,
                            family_level=family_level, family_union_status=family_union_status,
                            other=other, game_hour=game_hour)
    initial_values = conditions.values()
    values = sorted(initial_values.items())
    points, score = totals(state, other)
    packets = [build_initial(conditions.completed, levels=levels(state, other), total_points=points,
                             total_score=score, requirements=values[:5700]), build_charm_sync(0, role_charm(state))]
    packets.extend(build_requirement_value(rid, value) for rid, value in values[5700:])
    ready = sorted(conditions.ready(now))
    packets.extend(build_requirement_refresh(ready[i:i + MAX_REFRESH]) for i in range(0, len(ready), MAX_REFRESH))
    if condition_values is not None:
        condition_values.clear()
        condition_values.update(initial_values)
    if ready_conditions is not None:
        ready_conditions.clear()
        ready_conditions.update(ready)
    return packets


def grant(store, draft, rewards, key, stamp, *, mail=False, flags=1):
    """只修改提案；任一奖励不可交付时由调用方放弃整个事务。"""
    items, experience = [], 0
    for kind, a, b in rewards:
        if kind == 1:
            offer = Offer('achievement.' + key, a, b, 'points', 0, flags)
            store._offer(offer)
            if mail:
                items.append([a, b, flags])
            else:
                store._deliver(draft, offer, 1)
        elif kind == 2:
            ensure(draft)['titles'].setdefault(str(a), stamp)
        elif kind == 5:
            if a != 1:
                raise PurchaseError('未识别的成就阅历奖励类型')
            experience += b
        elif kind == 7:
            from additional_attributes import normalize
            source = normalize(a, source_kind='achievement')
            if source['unresolved_nonzero']:
                raise PurchaseError('成就属性包含尚未解析的原始字段')
        elif kind == 9:
            if a not in MONEY:
                raise PurchaseError('未识别的成就货币类型：' + str(a))
            currency = MONEY[a]
            balance = draft.wallets.get(currency, 0) + b
            if not 0 <= balance <= MAX_MONEY:
                raise PurchaseError('成就奖励超过货币余额上限')
            draft.wallets[currency] = balance
        elif kind == 10:
            pass  # 魅力由持久化完成记录统一投影，避免重复累计。
        elif kind == 12:
            from native_appearance_unlock import achievement_rules
            if a not in achievement_rules():
                raise PurchaseError('成就妆容不在原始解锁表中')
            draft.appearance_unlocks = sorted(set((*draft.appearance_unlocks, a)))
        else:
            raise PurchaseError('尚未接通的原生成就奖励类型：' + str(kind))
    if items:
        ensure(draft)['mail'][key] = dict(sent=stamp, read_at=0, claimed=False, taken=0, items=items)
    return experience


def handle_completion(mall, role, emit, mid, inner, *, gongli=None, zhanli=None,
                      attributes=None, family_level=None, prepare_profile=None, post_commit=None,
                      family_union_status=None, experience=None, other=None, game_hour=None):
    from wardrobe_achievements import rules as wardrobe_rules, role_charm
    from gongli_achievements import rules as power_rules
    try:
        ids = decode_completion(mid, inner, mall.actor)
        if any(aid == 0 for aid in ids):
            raise ValueError('成就编号不能为空')
    except ValueError as error:
        emit('achievement_rejected', actor=mall.actor, reason=str(error))
        return []
    store = mall.store
    updates, profile, exp = [], None, 0
    definitions = catalog()['definitions']
    with transaction_lock(store):
        state = store.state
        try:
            store.assert_current_save()
        except (PurchaseError, OSError) as error:
            emit('achievement_rejected', actor=mall.actor, reason=str(error))
            points, score = totals(state, other)
            ranks = levels(state, other)
            if mid == BATCH_COMPLETE_REQ:
                return [build_batch_complete([(aid, REJECTED, 0) for aid in ids],
                    levels=ranks, total_points=points, total_score=score)]
            return [build_achievement_complete(ids[0], 0, error=REJECTED,
                total_points=points, total_score=score, levels=ranks)]
        stamp = int(store.wall_clock())
        draft = deepcopy(state)
        conditions = Conditions(draft, role, gongli=gongli, zhanli=zhanli, attributes=attributes,
                                family_level=family_level, family_union_status=family_union_status,
                                other=other, game_hour=game_hour)
        added = []
        try:
            pending = set(ids) - conditions.completed.keys()
            while pending:
                ready = [aid for aid in sorted(pending) if str(aid) in definitions
                         and conditions.eligible(definitions[str(aid)], stamp)]
                if not ready:
                    break
                for aid in ready:
                    row = definitions[str(aid)]
                    legacy = wardrobe_rules().get(aid)
                    if legacy is not None:
                        draft.wardrobe_achievements[aid] = stamp
                    elif aid in power_rules():
                        draft.gongli_achievements[aid] = stamp
                    else:
                        ensure(draft)['completed'][str(aid)] = stamp
                    # 已恢复的收藏奖励保留其绑定标记与背包交付约定。
                    exp += grant(store, draft, row['rewards'], str(aid), stamp,
                                 mail=legacy is None and row['eAchvItemRewardType'] == 0,
                                 flags=legacy.get('item_flags', 0) if legacy else 1)
                    added.append(aid)
                    conditions.completed[aid] = stamp
                    pending.remove(aid)
            if added:
                if exp:
                    from actor_experience_state import credit
                    credit(draft, role, exp)
                if any(kind == 7 for aid in added for kind, a, b in definitions[str(aid)]['rewards']):
                    if prepare_profile is None:
                        raise PurchaseError('成就属性奖励缺少角色属性服务')
                    profile, draft.powers = prepare_profile(draft)
                if draft.actor_experience and draft.actor_experience['level'] != role['level']:
                    if experience is None:
                        raise PurchaseError('成就阅历奖励缺少角色升级服务')
                    token = hashlib.md5(('achievement.' + str(mall.actor)).encode()).hexdigest() + '.' + hashlib.sha256(inner).hexdigest()
                    ensure(draft)['experience_receipts'][token] = added
                    from actor_experience_rewards import ExperienceDeliveryError
                    try:
                        updates.extend(experience.commit(draft, 'achievement', token))
                    except ExperienceDeliveryError as error:
                        from native_system_chat import build_system_chat
                        updates.append(build_system_chat(str(error),server_time=stamp))
                    profile = None  # 升级服务已经按目标等级重新计算成就属性。
                else:
                    store._commit(draft)
                mall._restore()
                if profile is not None:
                    updates.extend(post_commit(profile))
                emit('achievement_completed', actor=mall.actor, achievements=added)
            actual = completed(store.state, other)
            rows = [(aid, 0, actual[aid]) if aid in actual else (aid, REJECTED, 0) for aid in ids]
        except (ValueError, OSError) as error:
            emit('achievement_rejected', actor=mall.actor, reason=str(error))
            actual = completed(store.state, other)
            rows = [(aid, 0, actual[aid]) if aid in actual else (aid, REJECTED, 0) for aid in ids]
            added = [aid for aid in added if aid in actual]
        points, score = totals(store.state, other)
        ranks = levels(store.state, other)
        if mid == BATCH_COMPLETE_REQ:
            packets = [build_batch_complete(rows, levels=ranks, total_points=points, total_score=score)]
        else:
            aid, error, finished = rows[0]
            packets = [build_achievement_complete(aid, finished, error=error, total_points=points, total_score=score, levels=ranks)]
        increment = role_charm(store.state) - role_charm(state)
        if any(error == 0 for aid, error, finished in rows):
            packets.append(build_charm_sync(increment, role_charm(store.state)))
        if added:
            try:
                import wardrobe_title
                before_titles = wardrobe_title.owned(state, now=store.wall_clock())
                for title in wardrobe_title.owned(store.state, now=store.wall_clock()) - before_titles:
                    packets.append(wardrobe_title.acquired(title, state=store.state))
                packets.extend(mall.snapshot_packets())
                packets.append(mall.money())
                if exp and store.state.actor_experience['level'] == role['level']:
                    from actor_experience_state import packet
                    packets.append(packet(store.state, role))
                from native_appearance_unlock import snapshot
                if state.appearance_unlocks != store.state.appearance_unlocks:
                    packets.append(snapshot(store.state, bytes.fromhex(role['model'])))
            except (ValueError, OSError) as error:
                emit('achievement_completion_sync_failed', actor=mall.actor, reason=str(error))
        return [*packets, *updates]


class Achievements:
    def __init__(self, coordinator, emit):
        self.c, self.emit = coordinator, emit
        self.values = {}
        self.ready = set()
        self.last_state = None
        self.last_profile = None
        self.last_family_context = None
        self.time_context = None
        self.last_time_values = None
        self.next_sync = 0
        self.shengyuan_due = None

    def begin_client_login(self):
        self.last_state = None
        self.next_sync = 0
        self.shengyuan_due = None

    def grant_shengyuan(self):
        if not self.c.role.get('shengyuan_eligible'):
            return []
        from native_system_chat import build_system_chat
        store = self.c.active[2].store
        key = str(SHENGYUAN_ID)
        with transaction_lock(store):
            if key in store.state.achievements.get('completed', {}):
                return []
            stamp = int(store.wall_clock())
            draft = deepcopy(store.state)
            ensure(draft)['completed'][key] = stamp
            other = self.c.fitting_lottery.shop.completed_achievements()
            points, score = totals(draft, other)
            packets = [build_achievement_complete(SHENGYUAN_ID, stamp, total_points=points,
                                                   total_score=score, levels=levels(draft, other))]
            try:
                store.assert_current_save()
                store._commit(draft)
            except (OSError, PurchaseError) as error:
                self.emit('achievement_rejected', actor=store.actor, achievement=SHENGYUAN_ID, reason=str(error))
                return [build_system_chat('成就【生缘】保存失败，请重新选择角色进入游戏。', server_time=stamp)]
        self.emit('achievement_completed', actor=store.actor, achievements=[SHENGYUAN_ID])
        return packets

    def _schedule_shengyuan(self):
        # 进场初始包早于聊天栏和成就界面。以本角色的首次成就请求为准，错开开场奖励。
        if not self.c.scene_ready or self.shengyuan_due is not None or not self.c.role.get('shengyuan_eligible'):
            return
        store = self.c.active[2].store
        progress = store.state.achievements
        if (str(SHENGYUAN_ID) in progress.get('completed', {})
                and not progress.get('shengyuan_notified', False)):
            self.shengyuan_due = store.mono_clock() + 3

    def shengyuan_notices(self, notice):
        from native_system_chat import build_screen_notice, build_system_chats
        store = self.c.active[2].store
        if (self.shengyuan_due is None or not self.c.scene_ready
                or store.mono_clock() < self.shengyuan_due or store.state.travel['pending'] is not None):
            return
        self.shengyuan_due = None
        name = catalog()['definitions'][str(SHENGYUAN_ID)]['strAchvName']
        stamp = int(store.wall_clock())
        yield build_screen_notice(f'获得成就【{name}】', server_time=stamp)
        yield build_system_chats([f'恭喜你达成了成就【{name}】！', notice], server_time=stamp)
        # 本地服务写完两包才继续迭代。中途断开时保留原获得时间，下次进场补提示。
        try:
            with transaction_lock(store):
                draft = deepcopy(store.state)
                draft.achievements['shengyuan_notified'] = True
                store._commit(draft)
        except (OSError, PurchaseError) as error:
            self.emit('shengyuan_notice_save_failed', actor=store.actor, reason=str(error))
            return
        self.emit('shengyuan_notice_sent', actor=store.actor, achievement=SHENGYUAN_ID)

    def initial_family_context(self):
        self.c.active[2].store.assert_current_save()
        family_level, union_status = self.c.social.achievement_family_context()
        # 首次轮询前退帮时，也要清零初始包已发送的全部帮派等级条件。
        self.values.update((row['dwAchvReqId'], int(family_level))
                           for row in event_requirements()[66])
        self.values.update(zip((1444, 1443), map(int, union_status)))
        return family_level, union_status

    def observe_context(self, context):
        c = self.c
        store = c.active[2].store
        if (not c.scene_ready or store.state.travel['pending'] is not None
                or (context['scene'], int(context['actor']), context['map_id']) !=
                   (c.npcs.scene, store.actor, c.travel.location['map_id'])):
            return
        if not -0.1 <= store.wall_clock() - context['sampled_at_ms'] / 1000 <= 1:
            return
        self.time_context = dict(scene=context['scene'], actor=int(context['actor']), map_id=context['map_id'],
                                 sampled_at_ms=context['sampled_at_ms'], game_hour=context['game_hour'])
        from achievement_catalog import event_requirements, place_requirements
        requirements = [row['dwAchvReqId'] for row in event_requirements().get(19, ())
                        if tuple(row[f'iAchvReqParam{i}'] for i in range(1, 7)) ==
                           (context['map_id'], context['region_id'], 0, 0, 0, 0)]
        if context['region_id']:
            places = place_requirements()
            for region_id in dict.fromkeys((0, context['region_id'])):
                requirements.extend(places.get((context['map_id'], region_id), ()))
        with transaction_lock(store):
            from achievement_events import learned_identities
            identities=learned_identities(store.state)
            reached=context.get('reached_areas')
            if reached is not None:
                requirements.extend(row['dwAchvReqId'] for row in event_requirements()[20]
                                    if row['iAchvReqParam1'] == context['map_id']
                                    and row['iAchvReqParam2'] in reached
                                    and (not row['iAchvReqParam3'] or
                                         bool(identities & {row['iAchvReqParam3'],row['iAchvReqParam4']})))
                game_hour = context['game_hour']
                if game_hour is not None:
                    requirements.extend(row['dwAchvReqId'] for row in event_requirements().get(388, ())
                                        if row['iAchvReqParam1'] == context['map_id']
                                        and row['iAchvReqParam2'] in reached
                                        and (not row['iAchvReqParam3'] or
                                             bool(identities & {row['iAchvReqParam3'],row['iAchvReqParam4']}))
                                        and time_window_contains(game_hour, row['iAchvReqParam5'],
                                                                 row['iAchvReqParam6']))
            seen = store.state.achievements.get('counters', {})
            missing = [rid for rid in requirements if not seen.get(str(rid), 0)]
            if missing:
                draft = deepcopy(store.state)
                ensure(draft)['counters'].update((str(rid), 1) for rid in missing)
                store.assert_current_save()
                store._commit(draft)

    def observe_talk(self, point):
        from achievement_catalog import event_requirements
        from achievement_events import learned_identities
        from native_system_chat import build_system_chat
        store=self.c.active[2].store
        with transaction_lock(store):
            identities=learned_identities(store.state)
            rows=[row for kind in (29,31) for row in event_requirements()[kind]
                  if row['iAchvReqParam1']==point['template_id']
                  and (kind==29 or bool(identities & {row['iAchvReqParam2'],row['iAchvReqParam3']}))]
            seen=store.state.achievements.get('counters',{})
            missing=[row['dwAchvReqId'] for row in rows if not seen.get(str(row['dwAchvReqId']),0)]
            if missing:
                draft=deepcopy(store.state)
                ensure(draft)['counters'].update((str(rid),1)for rid in missing)
                try:
                    store.assert_current_save()
                    store._commit(draft)
                except (OSError,PurchaseError) as error:
                    self.emit('achievement_talk_save_failed',actor=store.actor,reason=str(error))
                    return [build_system_chat('拜访进度保存失败，请再次与此人交谈。',server_time=int(store.wall_clock()))]
        return []

    def current_game_hour(self):
        context = self.time_context
        c = self.c
        store = c.active[2].store
        if (context is None or not c.scene_ready or store.state.travel['pending'] is not None
                or (context['scene'], context['actor'], context['map_id']) !=
                   (c.npcs.scene, store.actor, c.travel.location['map_id'])
                or not -0.1 <= store.wall_clock() - context['sampled_at_ms'] / 1000 <= 1):
            return None
        return context['game_hour']

    def handle(self, mid, inner):
        if mid not in REQUESTS:
            return None
        c = self.c
        mall, role = c.active[2], c.role
        if mid in (COMPLETE_REQ, BATCH_COMPLETE_REQ):
            with c.social.lock:
                family_level, union_status = c.social.achievement_family_context()
                before = mall.store.state
                packets = handle_completion(mall, role, self.emit, mid, inner,
                    gongli=c.profile['_ratings']['gongli'], zhanli=c.profile['_ratings']['zhanli'],
                    attributes=c.profile['fight'], family_level=family_level, family_union_status=union_status,
                    prepare_profile=c.prepare_identity_profile, post_commit=c.sync_shenbing_profile,
                    experience=c.experience, other=c.fitting_lottery.shop.completed_achievements(),
                    game_hour=self.current_game_hour())
            if packets:
                self._schedule_shengyuan()
            if packets and mall.store.state is not before:
                try:
                    packets.extend(self.sync(force=True))
                except (ValueError, OSError) as error:
                    self.emit('achievement_completion_sync_failed', actor=mall.actor, reason=str(error))
            return packets
        try:
            body = request_body(mid, inner)
            if int.from_bytes(inner[16:24], 'big') != mall.actor:
                raise ValueError('成就请求角色不匹配')
            if mid == 0x1D72:
                if body != b'\0':
                    raise ValueError('天下第一成就查询格式错误')
                mall.store.assert_current_save()
                from role_appearance_store import load_state
                winners = {}
                definitions = catalog()['definitions']
                for role_row in c.roles.roles:
                    state = mall.store.state if role_row['actor_id'] == mall.actor else load_state(
                        mall.store.path.parent, role_row, policies=mall.store.policies)
                    if state is None:
                        continue
                    for aid, stamp in completed(state).items():
                        wid = definitions[str(aid)]['dwBindWorldwideAchvId']
                        if wid:
                            row = (wid, stamp, role_row['actor_id'], role_row['name'])
                            previous = winners.get(wid)
                            if previous is None or (stamp, row[2]) < (previous[1], previous[2]):
                                winners[wid] = row
                return [build_worldwide([winners[key] for key in sorted(winners)])]
            if mid == 0x1D6F:
                if len(body) != 8:
                    raise ValueError('成就比较请求长度错误')
                target, = struct.unpack('>Q', body)
                if target == mall.actor:
                    mall.store.assert_current_save()
                    state = mall.store.state
                else:
                    from role_appearance_store import store_path
                    from native_purchase_store import PurchaseStore
                    path = store_path(mall.store.path.parent, target)
                    if not path.exists():
                        return [build_compare(target, {}, 0, error=REJECTED)]
                    state = PurchaseStore(path, target, mall.store.policies).state
                other=c.fitting_lottery.shop.completed_achievements(state)
                return [build_compare(target, completed(state,other), totals(state,other)[0])]
            if len(body) != 4:
                raise ValueError('成就等级领奖请求长度错误')
            line, = struct.unpack('>i', body)
            packets = self.claim_level(line)
            if packets:
                self._schedule_shengyuan()
            return packets
        except (ValueError, OSError) as error:
            self.emit('achievement_rejected', actor=mall.actor, reason=str(error))
            return []

    def claim_level(self, line):
        c = self.c
        mall = c.active[2]
        store = mall.store
        reward_confirmed = False
        try:
            if line not in range(4):
                raise PurchaseError('成就等级线编号错误')
            with transaction_lock(store):
                store.assert_current_save()
                draft = deepcopy(store.state)
                rank, claimed, score = levels(draft)[line]
                if rank > max(1, claimed):
                    for row in level_table()[line]:
                        if max(1, claimed) < row['iLv'] <= rank:
                            rewards = []
                            for i in range(1, 6):
                                kind, args = row[f'enRewardType{i}'], row[f'dwRewardParm{i}Array']
                                if kind == 1:
                                    rewards.append((1, args[0], args[1]))
                                elif kind == 2:
                                    rewards.append((9, args[0], args[1]))
                                elif kind == 3:
                                    balance = draft.wallets.get('xiuwei', 0) + args[0]
                                    if balance > MAX_MONEY:
                                        raise PurchaseError('成就修为奖励超过余额上限')
                                    draft.wallets['xiuwei'] = balance
                                elif kind == 4:
                                    rewards.append((2, args[0], 0))
                                elif kind:
                                    raise PurchaseError('未识别的成就等级奖励类型')
                            grant(store, draft, rewards, f'level.{line}.{row["iLv"]}', int(store.wall_clock()))
                    ensure(draft)['claimed_levels'][str(line)] = rank
                    store._commit(draft)
                    reward_confirmed = True
                    mall._restore()
                else:
                    reward_confirmed = claimed > 1
            from jingmai_protocol import build_xiuwei_sync
            import wardrobe_title
            return [build_level_reward(0, levels(store.state)), *mall.snapshot_packets(), mall.money(),
                    build_xiuwei_sync(store.state.wallets.get('xiuwei', 0)), *wardrobe_title.initial(store.state,now=store.wall_clock())]
        except (ValueError, OSError) as error:
            if reward_confirmed:
                self.emit('achievement_level_reward_sync_failed', actor=mall.actor, reason=str(error))
                return [build_level_reward(0, levels(store.state))]
            self.emit('achievement_level_reward_rejected', actor=mall.actor, reason=str(error))
            return [build_level_reward(REJECTED, levels(store.state))]

    def sync(self, *, force=False):
        c = self.c
        if not c.scene_ready or not c.cultivation._condition_state_sent:
            return []
        store = c.active[2].store
        now = time.monotonic()
        if not force and now < self.next_sync:
            return []
        try:
            store.assert_current_save()
        except PurchaseError as error:
            self.emit('achievement_sync_rejected', actor=store.actor, reason=str(error))
            return []
        self.next_sync = now + 1
        family_context = c.social.achievement_family_context()
        family_level, union_status = family_context
        game_hour = self.current_game_hour()
        conditions = Conditions(store.state, c.role, gongli=c.profile['_ratings']['gongli'],
                                zhanli=c.profile['_ratings']['zhanli'], attributes=c.profile['fight'],
                                family_level=family_level, family_union_status=union_status,
                                other=c.fitting_lottery.shop.completed_achievements(), game_hour=game_hour)
        from achievement_catalog import event_requirements
        time_values = {row['dwAchvReqId']: conditions.value(row)
                       for row in event_requirements().get(57, ())}
        if (not force and self._same_achievement_state(self.last_state, store.state)
                and self.last_profile is c.profile
                and self.last_family_context == family_context and self.last_time_values == time_values):
            return []
        values = conditions.values()
        ready = conditions.ready(int(store.wall_clock()))
        packets = [build_requirement_value(rid, values.get(rid, 0)) for rid in sorted(values.keys() | self.values.keys())
                   if values.get(rid, 0) != self.values.get(rid, 0)]
        changed = sorted(ready - self.ready)
        packets.extend(build_requirement_refresh(changed[i:i + MAX_REFRESH]) for i in range(0, len(changed), MAX_REFRESH))
        self.values, self.ready = values, ready
        self.last_state, self.last_profile = store.state, c.profile
        self.last_family_context = family_context
        self.last_time_values = time_values
        return packets

    @staticmethod
    def _same_achievement_state(prev, curr):
        if prev is curr:
            return True
        if prev is None or curr is None:
            return False
        # Skip full 21k-condition evaluation when a combat/tick commit only
        # updated powers, ready_at, shenbing_runtime, or live instance hp/casts.
        _IGNORED = frozenset(('powers', 'ready_at', 'shenbing_runtime', 'travel', 'achievements', '_social_revision'))
        pd = prev.__dict__
        cd = curr.__dict__
        if pd.keys() != cd.keys():
            return False
        for k, pv in pd.items():
            if k in _IGNORED:
                continue
            if cd[k] is not pv:
                return False
        if prev.achievements is not curr.achievements and prev.achievements != curr.achievements:
            return False
        pt = prev.travel
        ct = curr.travel
        if pt is not ct:
            if type(pt) is not dict or type(ct) is not dict or pt.keys() != ct.keys():
                return False
            for tk, tv in pt.items():
                if tk == 'instance':
                    cv = ct['instance']
                    if tv is cv:
                        continue
                    if type(tv) is not dict or type(cv) is not dict:
                        return False
                    for ik in ('id', 'map_id', 'phase', 'dead', 'yulingong', 'tianbofu', 'shensi'):
                        if tv.get(ik) != cv.get(ik):
                            return False
                elif ct[tk] is not tv and ct[tk] != tv:
                    return False
        return True
