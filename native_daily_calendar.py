"""每日打坐/怪物减负令：原额度、消耗和本地阅历同次提交。"""
import copy
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import time

import actor_experience_state
from calendar_daily_pool_protocol import build_exp_pool_sync, build_xiuwei_pool_sync
import daily_calendar_state
from jingmai_protocol import build_xiuwei_sync
from native_items import NormalItem, decode_use, build_result, build_used
from native_purchase_store import PurchaseError, transaction_lock
from native_system_chat import build_system_chat
from actor_experience_rewards import commit_reward, ExperienceDeliveryError

CATALOG = Path(__file__).resolve().parent / 'static/calendar/resources_daily_catalog.json'
SUPPORTED = (9554047, 9554048)


class DailyCalendar:
    def __init__(self, coordinator, mall, role, nonce, emit, *, catalog=None, clock=time.time, experience=None):
        self.c = coordinator
        self.mall = mall
        self.role = role
        self.nonce = nonce
        self.emit = emit
        self.clock = clock
        self.experience = experience
        self.catalog = json.loads(CATALOG.read_text(encoding='utf8')) if catalog is None else catalog

    def prepare(self, proposed):
        return daily_calendar_state.prepare(proposed, self.role['level'], self.clock(), self.catalog)

    def packets(self, progress):
        return [build_exp_pool_sync(progress['exp_pool']), build_xiuwei_pool_sync(progress['xiuwei_pool'])]

    def initial(self):
        store = self.mall.store
        with transaction_lock(store):
            proposed = copy.deepcopy(store.state)
            progress = self.prepare(proposed)
            if progress != store.state.daily_calendar:
                store.assert_current_save()
                store._commit(proposed)
        return self.packets(progress)

    def poll_replies(self):
        progress = self.mall.store.state.daily_calendar
        if progress['day'] == daily_calendar_state.day_start(self.clock()) and progress['level'] == self.role['level']:
            return []
        return [*self.initial(), actor_experience_state.packet(self.mall.store.state, self.role)]

    def responses(self, progress, receipt):
        store = self.mall.store
        return [*self.mall.snapshot_packets(), actor_experience_state.packet(store.state, self.role),
                build_xiuwei_sync(store.state.wallets.get('xiuwei', 0)), *self.packets(progress),
                build_used(receipt['template_id'], 1, receipt['bound']), bytes.fromhex(receipt['result_hex'])]

    def handle_request(self, mid, inner):
        if mid != 0x3e80 or len(inner) < 29 or inner[28] != 3:
            return None
        request = decode_use(inner)
        if int.from_bytes(inner[16:24], 'big') != self.mall.actor:
            return []
        store = self.mall.store
        token = self.nonce + '.' + hashlib.sha256(inner).hexdigest()
        with transaction_lock(store):
            return self._use(store, request, token)

    def _use(self, store, request, token):
        previous = store.state.daily_calendar['history'].get(token)
        if previous is not None:
            try:
                store.assert_current_save()
                proposed = copy.deepcopy(store.state)
                progress = self.prepare(proposed)
                if progress != store.state.daily_calendar:
                    store._commit(proposed)
            except (PurchaseError, OSError) as error:
                text = '已完成的减负事务暂时无法同步，请稍后重试。' if isinstance(error, OSError) else str(error)
                return [build_result(request['action'], -120008, previous['template_id'], request['callback']),
                        build_system_chat(text, server_time=int(self.clock()))]
            return self.responses(progress, previous)
        source = next((item for item in store.state.items
                       if (item.container, item.position) == (request['container'], request['position'])), None)
        if type(source) is not NormalItem or source.template_id not in SUPPORTED:
            return None
        proposed = copy.deepcopy(store.state)
        try:
            store.assert_current_save()
            if (request['container'] != 2 or request['batch'] not in (0, 1) or request['target_type'] != 0
                    or any(request['target']) or request['reward'] or request['slots'] or request['amounts']):
                raise PurchaseError('减负令仅支持背包内单次自身使用')
            if not self.c.scene_ready:
                raise PurchaseError('场景尚未加载完成')
            if self.c.travel.location['map_id'] == 260003:
                raise PurchaseError('该物品无法在潜龙之渊战场使用')
            cfg = self.catalog['items'][str(source.template_id)]
            if self.role['level'] < cfg['min_level'] or cfg['max_level'] and self.role['level'] > cfg['max_level']:
                raise PurchaseError('未达到减负令的原使用等级')
            progress = self.prepare(proposed)
            now_ms = int(self.clock() * 1000)
            if now_ms < progress['ready_at'].get(str(source.template_id), 0):
                raise PurchaseError('减负令尚在冷却中')
            index = cfg['native_pool_index']
            if not progress['exp_pool'][index]:
                raise PurchaseError('该项每日额度已全部完成')
            amount = next(row['amount'] for row in cfg['reward_steps_descending'] if self.role['level'] >= row['min_level'])
            exp = min(amount, progress['exp_pool'][index])
            xiuwei = min(amount, progress['xiuwei_pool'][index]) if source.template_id == 9554047 else 0
            maximum = self.catalog['growth'][str(self.role['level'])]['ullMaxXiuwei']
            if proposed.wallets.get('xiuwei', 0) + xiuwei > maximum:
                raise PurchaseError('修为已达到当前等级上限')
            if len(progress['history']) >= 4096:
                raise PurchaseError('每日完成事务记录已满')
            try:
                actor_experience_state.credit(proposed, self.role, exp)
            except ValueError as error:
                raise PurchaseError(str(error)) from error
            progress['exp_pool'][index] -= exp
            progress['xiuwei_pool'][index] -= xiuwei
            if xiuwei:
                proposed.wallets['xiuwei'] = proposed.wallets.get('xiuwei', 0) + xiuwei
            proposed.items.remove(source)
            if source.count > 1:
                proposed.items.append(replace(source, count=source.count - 1))
            receipt = dict(template_id=source.template_id, bound=int(bool(source.flags & 1)),
                           result_hex=build_result(request['action'], 0, source.template_id, request['callback']).hex())
            progress['ready_at'][str(source.template_id)] = now_ms + cfg['cooldown']
            progress['history'][token] = receipt
            if source.template_id == 9554048:
                from weekly_calendar_events import record
                record(proposed, 7088, exp, self.role['level'], now_ms / 1000)
            updates = commit_reward(self.mall, self.role, proposed, 'daily', token, self.experience)
        except ExperienceDeliveryError as error:
            return [build_system_chat(str(error), server_time=int(self.clock()))]
        except (ValueError, OSError) as error:
            self.emit('daily_calendar_rejected', actor=self.mall.actor, template_id=source.template_id, reason=str(error))
            text = '保存失败，减负令未消耗。' if isinstance(error, OSError) else str(error)
            return [build_result(request['action'], -120008, source.template_id, request['callback']),
                    build_system_chat(text, server_time=int(self.clock()))]
        if not updates:
            self.mall._restore()
        self.emit('daily_calendar_committed', actor=self.mall.actor, template_id=source.template_id,
                  experience=exp, xiuwei=xiuwei, policy='offline-original-daily-quota-clamp-v1',
                  pending_side_event=[50001, 100] if source.template_id == 9554047 else None)
        return [*updates, *self.responses(store.state.daily_calendar, receipt)]
