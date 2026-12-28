"""伙伴材料与养成状态共用商城存档的一次原子提交。"""
import copy
import hashlib
from dataclasses import replace

import native_partner_catalog as catalog
import partner_state
import partner_protocol
import native_partner_growth
import partner_gameplay
from native_items import NormalItem, decode_use, build_result, build_used
from native_purchase_store import Offer, PurchaseError, transaction_lock
from native_system_chat import build_system_chat


class NativePartners:
    def __init__(self, mall, role, emit, project_record=None, *, prepare_profile=None, post_commit=None):
        self.mall, self.role, self.emit = mall, role, emit
        self.project_record = project_record
        self.prepare_profile, self.post_commit = prepare_profile, post_commit
        self.profile_packets = []
        self.npc_rids = {}
        self.deployment_version = 0
        self.actor = role['actor_id']
        self.lock = transaction_lock(mall.store)

    def _record(self, partner_id, progression, state=None):
        state = self.mall.store.state.partners if state is None else state
        unlocked = int(str(partner_id) in state['owned'])
        if self.project_record is not None:
            record = dict(self.project_record(partner_id, progression))
            record['unlocked'] = unlocked
            record['npc_rid'] = self.npc_rids.get(partner_id, 0)
            return record
        record = native_partner_growth.project_record(
            partner_id, progression, state['equipment'], unlocked=unlocked)
        record['npc_rid'] = self.npc_rids.get(partner_id, 0)
        return record

    def _commit(self, proposed):
        profile = None
        if self.prepare_profile is not None:
            profile, proposed.powers = self.prepare_profile(proposed)
        self.mall.store._commit(proposed)
        self.mall._restore()
        if profile is not None and self.post_commit is not None:
            self.profile_packets.extend(self.post_commit(profile))

    def initial(self):
        with self.lock:
            state = self.mall.store.state.partners
            now = int(self.mall.store.wall_clock())
            try:
                owned = state['owned']
                partner_ids = sorted({*catalog.partners(), *(int(pid) for pid in owned)})
                records = [self._record(partner_id, owned.get(str(partner_id), partner_state.new_partner()), state)
                           for partner_id in partner_ids]
            except (PurchaseError, ValueError) as error:
                self.emit('partner_projection_unavailable', actor=self.actor, error=str(error))
                return None
            return partner_protocol.build_list(dict(
                partners=records, equipment=[native_partner_growth.equipment_record(row) for row in state['equipment']],
                equipment_cur_id=partner_gameplay.equipment_id(state),
                formation=state['battle_array'], infight=state['infight'],
                dispatches=[dict(id=int(key), partner_id=row['partner_ids'][0], end_time=row['ready_at'],
                                 count=row['claimed'], boss_reward=[row['claimed']] * 6)
                            for key, row in state['dispatches'].items()],
                dispatch_complete=partner_gameplay.module_remaining(state, now),
                dispatch_refresh_time=((now + 28800) // 86400 + 1) * 86400 - 28800,
                sea_war_score=0, forge_guarantees=partner_gameplay.guarantee_records(state)))

    def handle_request(self, mid, inner):
        with self.lock:
            self.profile_packets = []
            packets = self._handle_request(mid, inner)
            return None if packets is None else [*packets, *self.profile_packets]

    def _handle_request(self, mid, inner):
        if mid == 0x3e80:
            try:
                return self._import_equipment(inner)
            except ValueError as error:
                self.emit('partner_request_rejected', actor=self.actor, reason=str(error))
                return []
        if mid not in (partner_protocol.LIST_REQ, partner_protocol.UNLOCK_REQ,
                       partner_protocol.TRAINING_REQ,
                       partner_protocol.FORMATION_REQ, partner_protocol.INFIGHT_REQ,
                       partner_protocol.EQUIP_LIST_REQ, partner_protocol.DISPATCH_INFO_REQ, *partner_gameplay.MUTATIONS):
            return None
        try:
            command = partner_protocol.decode_request(mid, inner, self.actor)
        except ValueError as error:
            self.emit('partner_request_rejected', actor=self.actor, reason=str(error))
            return []
        if mid in (partner_protocol.LIST_REQ, partner_protocol.EQUIP_LIST_REQ, partner_protocol.DISPATCH_INFO_REQ):
            try:
                self._current_save()
            except (PurchaseError, ValueError, OSError) as error:
                self.emit('partner_query_rejected', actor=self.actor, mid=mid, reason=str(error))
                return [build_system_chat(str(error), server_time=int(self.mall.store.wall_clock()))]
        if mid == partner_protocol.LIST_REQ:
            packet = self.initial()
            return [packet] if packet is not None else []
        if mid == partner_protocol.EQUIP_LIST_REQ:
            state = self.mall.store.state.partners
            return [partner_protocol.build_equipment(0, [native_partner_growth.equipment_record(row) for row in state['equipment']],
                                                     partner_gameplay.equipment_id(state))]
        if mid == partner_protocol.DISPATCH_INFO_REQ:
            state = self.mall.store.state.partners
            return [partner_protocol.build_dispatch_info(partner_gameplay.dispatch_rows(state),
                    partner_gameplay.module_remaining(state, int(self.mall.store.wall_clock())))]
        if mid in partner_gameplay.MUTATIONS:
            return self._mutate(mid, command, inner)
        if mid == partner_protocol.TRAINING_REQ:
            return self._training(command, inner)
        if mid == partner_protocol.UNLOCK_REQ:
            partner_id = command['partner_id']
            try:
                partner_state._partner_id(partner_id, 'unlock partner id')
            except ValueError as error:
                self.emit('partner_request_rejected', actor=self.actor, reason=str(error))
                return []
            with self.lock:
                progression = self.mall.store.state.partners['owned'].get(
                    str(partner_id), partner_state.new_partner())
                try:
                    record = self._record(partner_id, progression)
                    record['unlocked'] = int(str(partner_id) in self.mall.store.state.partners['owned'])
                except (PurchaseError, ValueError) as error:
                    self.emit('partner_projection_unavailable', actor=self.actor, error=str(error))
                    return []
                try:
                    self.unlock(partner_id)
                except (PurchaseError, ValueError, OSError) as error:
                    self.emit('partner_request_failed', actor=self.actor, reason=str(error))
                    return [partner_protocol.build_unlock(-120008, record),
                            build_system_chat(str(error), server_time=int(self.mall.store.wall_clock()))]
                record['unlocked'] = 1
                return [*self.mall.snapshot_packets(), partner_protocol.build_unlock(0, record)]
        return self._select(mid, command, inner)

    def _select(self, mid, command, inner):
        request_id = hashlib.sha256(inner).hexdigest()
        formation = mid == partner_protocol.FORMATION_REQ
        action = 'selection_formation' if formation else 'selection_infight'
        with self.lock:
            result = 0
            try:
                self._current_save()
                params = self._operator()
                operations = self.mall.store.state.partners['operations']
                if request_id not in operations:
                    if len(operations) >= partner_state.MAX_RECEIPTS:
                        raise PurchaseError('伙伴操作记录已满。')
                    proposed = copy.deepcopy(self.mall.store.state)
                    changed = self._update_selection(proposed, mid, command, params)
                    proposed.partners['operations'][request_id] = dict(
                        action=action, partner_id=command.get('partner_id', 0), result={})
                    self._commit(proposed)
                    if changed:
                        self._selection_changed(mid, command)
            except (PurchaseError, ValueError, OSError) as error:
                self.emit('partner_request_failed', actor=self.actor, reason=str(error))
                result = -120008
            state = self.mall.store.state.partners
            if formation:
                return [partner_protocol.build_formation(result, state['battle_array'], state['infight'])]
            return [partner_protocol.build_infight(result, state['infight'])]

    def _import_equipment(self, inner):
        command = decode_use(inner)
        if command is None or command['container'] != 2:
            return None
        if int.from_bytes(inner[16:24], 'big') != self.actor:
            return None
        store = self.mall.store
        token = hashlib.sha256(inner).hexdigest()
        with self.lock:
            receipt = store.state.partners['operations'].get(token)
            source = next((item for item in store.state.items if item.container == 2 and item.position == command['position']), None)
            templates = {int(row['nItemId']): row for row in catalog.equipment().values() if int(row.get('nItemId', '0'))}
            replay = receipt is not None and receipt['action'] == 'equipment_import'
            if not replay and (type(source) is not NormalItem or source.template_id not in templates):
                return None
            tid = receipt['result']['template_id'] if replay else source.template_id
            try:
                self._current_save()
                self._operator()
                if replay:
                    return [*self.mall.snapshot_packets(), self.initial(),
                            build_result(command['action'], 0, tid, command['callback'])]
                if (command['action'] != 3 or command['batch'] not in (0, 1) or command['target_type']
                        or any(command['target']) or command['reward'] or command['slots'] or command['amounts']):
                    raise PurchaseError('请单件使用伙伴装备道具。')
                if source.subtype or source.expire_time or source.expire_duration:
                    raise PurchaseError('该伙伴装备道具带有尚未支持的附加数据。')
                if len(store.state.partners['equipment']) >= 100:
                    raise PurchaseError('伙伴装备背包已满。')
                if len(store.state.partners['operations']) >= partner_state.MAX_RECEIPTS:
                    raise PurchaseError('伙伴操作记录已满。')
                proposed = copy.deepcopy(store.state)
                index = proposed.items.index(source)
                if source.count == 1:
                    del proposed.items[index]
                else:
                    proposed.items[index] = replace(source, count=source.count - 1)
                rule = templates[tid]
                eid = partner_gameplay.equipment_id(proposed.partners) + 1
                quality = partner_gameplay.QUALITIES.index(rule['eQuality']) + 1
                proposed.partners['equipment'].append(dict(id=eid, template_id=int(rule['nId']), partner_id=0,
                    slot=partner_gameplay.POSITIONS.index(rule['ePos']), quality=quality))
                proposed.partners['operations'][token] = dict(action='equipment_import', partner_id=0,
                    result=dict(template_id=tid, equipment_ids=[eid]))
                self._commit(proposed)
            except (PurchaseError, ValueError, OSError) as error:
                self.emit('partner_equipment_import_rejected', actor=self.actor, reason=str(error))
                return [build_result(command['action'], -120008, tid, command['callback']),
                        build_system_chat(str(error), server_time=int(store.wall_clock()))]
            return [*self.mall.snapshot_packets(), self.initial(), build_used(tid, 1, source.flags),
                    build_result(command['action'], 0, tid, command['callback'])]

    def _training(self, command, inner):
        partner_id = command['partner_id']
        if partner_id not in catalog.partners():
            self.emit('partner_request_rejected', actor=self.actor, reason='伙伴编号无效')
            return []
        store = self.mall.store
        token = hashlib.sha256(inner).hexdigest()
        with self.lock:
            progression = store.state.partners['owned'].get(str(partner_id), partner_state.new_partner())
            record = self._record(partner_id, progression)
            record['unlocked'] = int(str(partner_id) in store.state.partners['owned'])
            try:
                self._current_save()
                self._operator()
                if not record['unlocked']:
                    raise PurchaseError('伙伴尚未解锁。')
                if token in store.state.partners['operations']:
                    return [*self.mall.snapshot_packets(), partner_protocol.build_training(0, record)]
                if len(store.state.partners['operations']) >= partner_state.MAX_RECEIPTS:
                    raise PurchaseError('伙伴训练记录已满。')
                updated, returned_chips = native_partner_growth.train(
                    progression, partner_id, command['level_increment'], command['chips'], self.role['level'])
                proposed = copy.deepcopy(store.state)
                for tid, count in command['chips']:
                    store._consume_exchange_items(proposed, tid, count)
                if returned_chips:
                    store._deliver(proposed, Offer('partner.training.excess', 3330200, returned_chips,
                                                   'points', 0, 1), 1)
                proposed.partners['owned'][str(partner_id)] = updated
                proposed.partners['operations'][token] = dict(action='training', partner_id=partner_id, result=updated)
                projected = self._record(partner_id, updated)
                # 序列化也在提交前完成，避免落盘后才发现客户端字段无法编码。
                reply = partner_protocol.build_training(0, projected)
                self._commit(proposed)
            except (PurchaseError, ValueError, OSError) as error:
                self.emit('partner_training_rejected', actor=self.actor, partner_id=partner_id, reason=str(error))
                return [partner_protocol.build_training(-120008, record),
                        build_system_chat(self._chat_error(partner_protocol.TRAINING_REQ, partner_id, error),
                                          server_time=int(store.wall_clock()))]
            self.emit('partner_trained', actor=self.actor, partner_id=partner_id, level=updated['level'], exp=updated['exp'])
            return [*self.mall.snapshot_packets(), reply]

    def _mutate(self, mid, command, inner):
        store = self.mall.store
        partner_id = command.get('partner_id', 0)
        if 'partner_id' in command and partner_id not in catalog.partners():
            self.emit('partner_request_rejected', actor=self.actor, reason='伙伴编号无效')
            return []
        token = hashlib.sha256(inner).hexdigest()
        with self.lock:
            def record(state):
                if not partner_id:
                    return None
                projected = self._record(partner_id, state['owned'].get(str(partner_id), partner_state.new_partner()), state)
                projected['unlocked'] = int(str(partner_id) in state['owned'])
                return projected
            try:
                self._current_save()
                self._operator()
                state = store.state.partners
                previous = state['operations'].get(token)
                if previous is not None:
                    # The full list already contains today's equipment, so never repeat an old removal delta.
                    detail = {} if mid == partner_protocol.WEAR_REQ else previous['result']
                    packet = partner_gameplay.reply(mid, command, 0, state, detail, record(state))
                    return self._operation_packets(mid, packet)
                if len(state['operations']) >= partner_state.MAX_RECEIPTS:
                    raise PurchaseError('伙伴操作记录已满。')
                proposed = copy.deepcopy(store.state)
                action, detail = partner_gameplay.apply(store, proposed, mid, command, int(store.wall_clock()), self.role['level'])
                if action == 'dispatch_reward':
                    from achievement_events import record as record_achievement_event
                    record_achievement_event(proposed, 363)
                proposed.partners['operations'][token] = dict(action=action, partner_id=partner_id, result=detail)
                packet = partner_gameplay.reply(mid, command, 0, proposed.partners, detail, record(proposed.partners))
                try:
                    self._commit(proposed)
                except (ValueError, OSError) as error:
                    # 已保存的回执证明事务成功，属性同步与背包刷新可随后恢复。
                    if token not in store.state.partners['operations']:
                        raise
                    self.emit('partner_operation_sync_failed', actor=self.actor, mid=mid, reason=str(error))
            except (PurchaseError, ValueError, OSError) as error:
                self.emit('partner_operation_rejected', actor=self.actor, mid=mid, reason=str(error))
                return [partner_gameplay.reply(mid, command, -120008, store.state.partners, {}, record(store.state.partners)),
                        build_system_chat(self._chat_error(mid, partner_id, error), server_time=int(store.wall_clock()))]
            return self._operation_packets(mid, packet)

    def _chat_error(self, mid, partner_id, error):
        message = str(error)
        if message != 'Insufficient exchange items':
            return message
        if mid == partner_protocol.ADVANCED_REQ:
            rule = next((r for r in catalog.tables()['promote'] if int(r['nPartnerId']) == partner_id), None)
            if rule is not None:
                cost_tid, cost_num = int(rule['nCostItemId']), int(rule['nCostItemNum'])
                have = sum(item.count for item in self.mall.store._exchange_candidates(self.mall.store.state, cost_tid))
                partner_name = catalog.partners().get(partner_id, {}).get('name', str(partner_id))
                return (f'伙伴破壁材料不足：背包中「{partner_name}」破壁藏心录({cost_tid})仅有 {have}/{cost_num} 个'
                        f'（若此前清空过背包导致任务藏心录缺失，可在总控台 GM 百宝箱补发道具 {cost_tid}）。')
        return '伙伴养成所需材料不足。'

    def _operation_packets(self, mid, packet):
        packets = []
        try:
            packets.extend(self.mall.snapshot_packets())
            packets.append(self.initial())
        except (ValueError, OSError) as error:
            self.emit('partner_operation_sync_failed', actor=self.actor, mid=mid, reason=str(error))
        return [*packets, packet]

    def _current_save(self):
        self.mall.store.assert_current_save()

    def _operator(self):
        params, = catalog.tables()['params']
        if self.role['level'] < int(params['nBaseOperatorLimit']):
            raise PurchaseError('达到' + params['nBaseOperatorLimit'] + '级后才可操作伙伴')
        return params

    def unlock(self, partner_id):
        partner_state._partner_id(partner_id, 'unlock partner id')
        with self.lock:
            self._current_save()
            self._operator()
            store = self.mall.store
            if str(partner_id) in store.state.partners['owned']:
                return False
            resource = catalog.partners()[partner_id]
            template_id, count = int(resource['frag_id']), int(resource['frag_count'])
            available = sum(item.count for item in store._exchange_candidates(store.state, template_id))
            if available < count:
                raise PurchaseError('解锁' + resource['name'] + '需要伙伴碎片'
                                    + str(template_id) + '共' + str(count) + '个')
            proposed = copy.deepcopy(store.state)
            store._consume_exchange_items(proposed, template_id, count)
            proposed.partners['owned'][str(partner_id)] = partner_state.new_partner()
            proposed.partners['skills'][str(partner_id)] = list(map(int, resource['skills'].split(';')))
            self._commit(proposed)
            self.emit('partner_unlocked', actor=self.actor, partner_id=partner_id,
                      fragment_id=template_id, fragment_count=count)
            return True

    def set_formation(self, formation):
        with self.lock:
            self._current_save()
            params = self._operator()
            store = self.mall.store
            proposed = copy.deepcopy(store.state)
            changed = self._update_selection(
                proposed, partner_protocol.FORMATION_REQ, dict(formation=formation), params)
            if not changed:
                return False
            self._commit(proposed)
            self._selection_changed(partner_protocol.FORMATION_REQ, dict(formation=formation))
            return True

    def set_infight(self, partner_id):
        with self.lock:
            self._current_save()
            store = self.mall.store
            params = self._operator()
            proposed = copy.deepcopy(store.state)
            command = dict(partner_id=partner_id)
            changed = self._update_selection(
                proposed, partner_protocol.INFIGHT_REQ, command, params)
            if not changed:
                return False
            self._commit(proposed)
            self._selection_changed(partner_protocol.INFIGHT_REQ, command)
            return True

    def _update_selection(self, proposed, mid, command, params):
        state = proposed.partners
        if mid == partner_protocol.FORMATION_REQ:
            formation = command['formation']
            partner_state._id_list(formation, 'formation', limit=7, zero=True)
            if len(formation) != 7:
                raise PurchaseError('伙伴阵容需要出战位和六个助战位')
            levels = [int(params['nFightOpenLevel'])]
            levels.extend(int(value) for value in params['nAssistOpenLevel'].split(';'))
            for partner_id, level in zip(formation, levels):
                if partner_id and str(partner_id) not in state['owned']:
                    raise PurchaseError('伙伴尚未解锁')
                if partner_id and self.role['level'] < level:
                    raise PurchaseError('该伙伴阵位需要角色达到' + str(level) + '级')
            if formation == state['battle_array']:
                return False
            state['battle_array'] = list(formation)
            return True
        partner_id = command['partner_id']
        partner_state._integer(partner_id, 0, partner_state.MAX_PARTNERS, 'infight')
        if partner_id and str(partner_id) not in state['owned']:
            raise PurchaseError('伙伴尚未解锁')
        if partner_id and partner_gameplay.busy(state, partner_id):
            raise PurchaseError('伙伴正在行侠，请先领取行侠奖励。')
        if partner_id == state['infight']:
            return False
        state['infight'] = partner_id
        return True

    def _selection_changed(self, mid, command):
        if mid == partner_protocol.INFIGHT_REQ:
            self.deployment_version += 1
            self.npc_rids.clear()
            self.emit('partner_infight_saved', actor=self.actor, partner_id=command['partner_id'])
        else:
            self.emit('partner_formation_saved', actor=self.actor, formation=command['formation'])
