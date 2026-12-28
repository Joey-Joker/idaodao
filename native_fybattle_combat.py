"""同一馥郁Store内提交原技能输入、绝对冷却及自身控制事件。"""
from copy import copy, deepcopy
from hashlib import sha256
import math
import re

from native_fybattle_cast_plan import plan, ready_roots, cooldown, CONTROL_BUFFS
from native_fybattle_skill_resources import contains_skill, resources as skill_resources
from native_fybattle_equipment import resources as equipment_resources
from native_fybattle_lifecycle import is_context
from native_purchase_store import PurchaseError, transaction_lock
from native_buff_protocol import build_buff_add, build_buff_remove
from skill_protocol import SkillEntry, build_learn_all, decode_cast_request, build_cast_visual_probe
from skill_support import build_cast_failure
from native_skill_cooldowns import build_skill_cooldown
from native_dungeon_packets import build_unit_powers
from native_shenbing_advanced import entry_categories

MAX_RECEIPTS = 4096


def skill_attribute(row, kind, identifier):
    if kind == 'ID':
        return row['id'] == identifier
    if kind == 'Group':
        return row['group_at8'] == identifier
    if kind == 'Category':
        return identifier in entry_categories(row)
    if kind in ('Category1', 'Category2', 'Category3', 'Category4'):
        return entry_categories(row, fixed=True)[int(kind[-1]) - 1] == identifier
    raise ValueError('未覆盖的原技能属性: ' + kind)


def empty(actor):
    return dict(version=1, actor=actor, next_serial=1, cooldowns={}, gcd={}, receipts={}, buffs={}, pending=None)


def validate(value):
    if (type(value) is not dict or set(value) != {'version', 'actor', 'next_serial', 'cooldowns', 'gcd',
            'receipts', 'buffs', 'pending'} or value['version'] != 1
            or type(value['actor']) is not int or not 0 < value['actor'] < 2**64
            or type(value['next_serial']) is not int or not 1 <= value['next_serial'] < 2**32):
        raise PurchaseError('馥郁技能账本结构无效')
    roots = set(map(str, skill_resources()['roots']))
    for name in ('cooldowns', 'gcd'):
        rows = value[name]
        if type(rows) is not dict or any(type(v) is not int or v < 0 for v in rows.values()):
            raise PurchaseError('馥郁技能冷却账本无效')
        allowed = roots if name == 'cooldowns' else {
            str(g['id']) for sid in skill_resources()['roots'] for g in cooldown(sid)['groups']}
        if not rows.keys() <= allowed:
            raise PurchaseError('馥郁技能冷却来源无效')
    if type(value['receipts']) is not dict or len(value['receipts']) > MAX_RECEIPTS:
        raise PurchaseError('馥郁技能回执无效')
    for token, receipt in value['receipts'].items():
        if (re.fullmatch('[0-9a-f]{64}', token) is None or type(receipt) is not dict
                or set(receipt) != {'request_sha256', 'spell', 'flow', 'sequence', 'at'}
                or re.fullmatch('[0-9a-f]{64}', receipt['request_sha256']) is None
                or receipt['spell'] not in ready_roots()
                or any(type(receipt[k]) is not int for k in ('spell', 'flow', 'sequence', 'at'))
                or not 0 <= receipt['flow'] < 2**16 or not 0 <= receipt['sequence'] < 2**32
                or receipt['at'] < 0):
            raise PurchaseError('馥郁技能回执字段无效')
    if type(value['buffs']) is not dict:
        raise PurchaseError('馥郁技能Buff账本无效')
    for key, buff in value['buffs'].items():
        if (not key.isdecimal() or not 0 < int(key) < value['next_serial']
                or type(buff) is not dict or set(buff) != {'id', 'root', 'source_guid', 'at', 'until'}
                or any(type(v) is not int for v in buff.values())
                or buff['id'] not in CONTROL_BUFFS or buff['root'] not in ready_roots()
                or not 0 < buff['source_guid'] < 2**64 or not 0 <= buff['at'] < buff['until']):
            raise PurchaseError('馥郁技能Buff字段无效')
        if not any(bid == buff['id'] and ms == buff['until'] - buff['at']
                   for _, bid, ms in plan(buff['root'])['events']):
            raise PurchaseError('馥郁技能Buff与原动作不符')
    pending = value['pending']
    if pending is not None:
        if (type(pending) is not dict or set(pending) != {'token', 'root', 'source_guid', 'at', 'cursor'}
                or pending['token'] not in value['receipts'] or pending['root'] not in ready_roots()
                or any(type(pending[k]) is not int for k in ('root', 'source_guid', 'at', 'cursor'))
                or not 0 < pending['source_guid'] < 2**64 or pending['at'] < 0
                or not 0 <= pending['cursor'] <= len(plan(pending['root'])['events'])
                or value['receipts'][pending['token']]['spell'] != pending['root']
                or value['receipts'][pending['token']]['at'] != pending['at']):
            raise PurchaseError('馥郁技能动作游标无效')


def clear(value, actor):
    packets = [build_buff_remove(actor, buff['id'], int(serial)) for serial, buff in value['buffs'].items()]
    value['buffs'].clear()
    value['pending'] = None
    return packets


def owned(profile, state, at):
    local = profile.get('_fybattle_local')
    context = state.travel['instance']
    if (local is None or not is_context(context) or context['phase'] != 'active'
            or state.travel['pending'] is not None or local['instance'] != context['id']):
        return {}
    ledger = state.identity['activities']['fybattle']
    if ledger['phase'] != 'running' or ledger['instance_id'] != context['id']:
        return {}
    effective = set(local['equipment_guids'])
    result = {}
    for item in ledger['containers'].get('equipment', ()):
        if item['guid'] in effective and (not item['expire_time'] or at < item['expire_time'] * 1000):
            for sid in equipment_resources()['equipment'][str(item['template_id'])]['effect']['spells']:
                result.setdefault(sid, []).append(item['guid'])
    return result


class Combat:
    def __init__(self, service):
        self.service = service
        self.c = service.c
        self.store = service.backend.store

    def permission_packets(self, profile, proposed):
        granted = owned(profile, proposed, round(self.store.wall_clock() * 1000))
        entries = [SkillEntry(**row) for row in profile['skill_entries']]
        for sid in sorted(granted.keys() & ready_roots()):
            row = skill_resources()['rows'][str(sid)]
            entries.append(SkillEntry(row['group_at8'], row['original_fields']['m_nLevel'], sid))
        from native_career_max_ranks import upgrade_entries
        return [build_learn_all(self.store.actor, upgrade_entries(entries))]

    def prepare_profile(self, profile, proposed):
        state = proposed.identity['activities'].get('fybattle')
        packets = []
        if state is not None and state['version'] == 3:
            active = owned(profile, proposed, round(self.store.wall_clock() * 1000))
            value = state['combat']
            pending = value['pending']
            if pending and pending['source_guid'] not in active.get(pending['root'], ()):
                packets.extend(clear(value, self.store.actor))
            else:
                for serial, buff in list(value['buffs'].items()):
                    if buff['source_guid'] not in active.get(buff['root'], ()):
                        packets.append(build_buff_remove(self.store.actor, buff['id'], int(serial)))
                        del value['buffs'][serial]
        packets.extend(self.permission_packets(profile, proposed))
        return packets

    def _buff_facts(self, buffs, mode, identifier):
        definitions = self.c.profile['resources']['fybattle_effects']['buff_definitions']
        for buff in buffs.values():
            row = definitions[str(buff['id'])]['original_fields']
            if (mode == 'ID' and buff['id'] == identifier or mode == 'Group' and row['Group'] == identifier
                    or mode == 'Category' and identifier in [row['Category1'], row['Category2'],
                        row['Category3'], row['Category4'], *row['CategoryArray']]):
                return True
        entry = self.c.active[0].entry_skills
        if entry.state is not None and entry.members(entry.state, self.store.actor, mode, identifier, entry.clock()):
            return True
        return False

    def _condition(self, cells, buffs, event_row):
        stack = []
        for cell in cells:
            name = cell['operation_name']
            args = [arg['value'] for arg in cell['arguments']]
            if name == 'Not':
                stack.append(not stack.pop())
            elif name in ('And', 'Or'):
                right, left = stack.pop(), stack.pop()
                stack.append(left and right if name == 'And' else left or right)
            elif name == 'None':
                stack.append(True)
            elif name == 'IsHaveBuff':
                if args[0] != 'EventSource' or args[3:] != ['Stack', '1', 'Source', 'All', '>=', '0', 'True']:
                    raise PurchaseError('该原Buff条件尚无本地执行器')
                stack.append(self._buff_facts(buffs, args[1], int(args[2])))
            elif name == 'IsEventSkillAttrib':
                stack.append(skill_attribute(event_row, args[0], int(args[1])))
            else:
                raise PurchaseError('该原条件尚无本地执行器: ' + name)
        if len(stack) > 1:
            raise ValueError('原条件栈未归约')
        return stack[0] if stack else True

    def _outgoing(self, value, row):
        definitions = self.c.profile['resources']['fybattle_effects']['buff_definitions']
        for serial, buff in list(value['buffs'].items()):
            callback = definitions[str(buff['id'])]['original_fields']['SkillOutFunc']
            for frame in callback.get('commands', ()):
                cells = [dict(operation_name=c['mName'], arguments=[dict(value=p['mValue'])
                    for p in c['mParams']]) for c in frame['mCondition']]
                if not self._condition(cells, value['buffs'], row):
                    continue
                for op in frame['mAction']:
                    if op['mName'] in ('BlockEvent', 'InterruptSkill', 'DestructBuff'):
                        # 原打断/销毁链尚未接入的职业入口不能绕过；拒绝不发布、不扣费。
                        raise PurchaseError('当前原动作限制施放，请等待本段结束')
                    if op['mName'] != 'ErrorMsg':
                        raise ValueError('未覆盖的馥郁自身Buff出口: ' + op['mName'])

    def active_buffs(self):
        context = self.store.state.travel['instance']
        if (not is_context(context) or context['phase'] != 'active' or not self.c.scene_ready
                or self.store.state.travel['pending'] is not None or self.store.state.powers[0][0] <= 0
                or context['session'] != self.c.session_nonce):
            return {}
        ledger = self.store.state.identity['activities'].get('fybattle')
        if ledger is None or ledger['instance_id'] != context['id']:
            return {}
        state = self.service.backend._state()
        if state['version'] != 3 or state['phase'] != 'running' or state['instance_id'] != context['id']:
            return {}
        now = round(self.store.wall_clock() * 1000)
        granted = owned(self.c.profile, self.store.state, now)
        return {serial: buff for serial, buff in state['combat']['buffs'].items()
                if buff['at'] <= now < buff['until']
                and buff['source_guid'] in granted.get(buff['root'], ())}

    def guard_request(self, mid, inner):
        if mid not in (0x4, 0xc, 0x172):
            return None
        buffs = self.active_buffs()
        if not buffs:
            return None
        if int.from_bytes(inner[16:24], 'big') != self.store.actor:
            return []
        if mid in (0x4, 0xc):
            definitions = self.c.profile['resources']['fybattle_effects']['buff_definitions']
            bound = any(op['mName'] == 'ModifyStatus'
                and [p['mValue'] for p in op['mParams']] in
                    (['StatusBind', '1'], ['StatusGaze', '1'])
                for buff in buffs.values()
                for frame in definitions[str(buff['id'])]['original_fields']['PersistFunc'].get('commands', ())
                for op in frame['mAction'])
            if bound:
                # 仍用原解析器校验完整报文，真实位置及地形采样不前移。
                copy(self.c.movement).observe(mid, inner)
                return []
            return None
        request = decode_cast_request(inner)
        sid = request['spell_id']
        if contains_skill(sid):
            return None
        rows = [row for row in self.c.profile['resources']['rows'] if row['id'] == sid]
        if not rows:
            return [build_cast_failure(sid, request['request_flow'])]
        try:
            self._outgoing(dict(buffs=buffs), rows[0])
        except PurchaseError:
            return [build_cast_failure(sid, request['request_flow'])]
        return None

    def _advance(self, value, now):
        packets = []
        for serial, buff in list(value['buffs'].items()):
            if now >= buff['until']:
                packets.append(build_buff_remove(self.store.actor, buff['id'], int(serial)))
                del value['buffs'][serial]
        pending = value['pending']
        if pending is not None:
            compiled = plan(pending['root'])
            events = compiled['events']
            from literal_skill_books import NATIVE_STATUSES
            definitions = self.c.profile['resources']['fybattle_effects']['buff_definitions']
            while pending['cursor'] < len(events):
                offset, bid, lifetime = events[pending['cursor']]
                start, end = pending['at'] + offset, pending['at'] + offset + lifetime
                if start > now:
                    break
                pending['cursor'] += 1
                if end <= now:
                    continue
                serial = value['next_serial']
                if serial == 2**32 - 1:
                    raise PurchaseError('馥郁技能Buff序号已满')
                value['next_serial'] += 1
                buff = dict(id=bid, root=pending['root'], source_guid=pending['source_guid'], at=start, until=end)
                row = definitions[str(bid)]['original_fields']
                statuses = []
                for frame in row['PersistFunc'].get('commands', ()):
                    if frame['mCondition']:
                        raise ValueError('当前自身Buff含未执行的持续条件')
                    for op in frame['mAction']:
                        if op['mName'] != 'ModifyStatus':
                            raise ValueError('当前自身Buff含未执行的持续效果')
                        args = [p['mValue'] for p in op['mParams']]
                        statuses.append((NATIVE_STATUSES[args[0]], int(args[1])))
                packets.append(build_buff_add(self.store.actor, bid, self.store.actor, serial,
                                              end - now, statuses=statuses))
                value['buffs'][str(serial)] = buff
            if now >= pending['at'] + compiled['duration_ms'] and pending['cursor'] == len(events):
                value['pending'] = None
        return packets

    def _snapshot(self, value, now):
        packets = []
        for key, until in value['cooldowns'].items():
            binding = cooldown(int(key))
            remaining = max(0, until - now)
            packets.append(build_skill_cooldown(binding, remaining_ms=min(remaining, binding['native_cd_ms'])))
        from cooldown_protocol import CooldownRow, build_cooldown_instance
        groups = [CooldownRow(0, int(key), until - now, until - now)
                  for key, until in value['gcd'].items() if until > now]
        if groups:
            packets.append(build_cooldown_instance(groups))
        return packets

    def handle_request(self, mid, inner):
        if mid != 0x172:
            return None
        request = decode_cast_request(inner)
        sid, flow = request['spell_id'], request['request_flow']
        if not contains_skill(sid):
            return None
        if int.from_bytes(inner[16:24], 'big') != self.store.actor:
            raise ValueError('foreign fybattle skill owner')
        try:
            with transaction_lock(self.store):
                self.store.assert_current_save()
                original = self.service.backend._state()
                if not self.c.scene_ready or original['phase'] != 'running':
                    raise PurchaseError('馥郁真实场景尚未加载完成')
                if self.store.state.powers[0][0] <= 0:
                    raise PurchaseError('死亡状态无法施放馥郁技能')
                if sid not in ready_roots():
                    raise PurchaseError('该原技能的目标、位移或后继效果尚未接通')
                proposed = deepcopy(self.store.state)
                state = proposed.identity['activities']['fybattle']
                if state['version'] == 2:
                    state.update(version=3, combat=empty(self.store.actor))
                value = state['combat']
                now = round(self.store.wall_clock() * 1000)
                token = sha256(original['instance_id'].to_bytes(8, 'big')
                    + request['sequence_id'].to_bytes(4, 'big') + flow.to_bytes(2, 'big')).hexdigest()
                digest = sha256(inner).hexdigest()
                previous = value['receipts'].get(token)
                if previous is not None:
                    if previous['request_sha256'] != digest:
                        raise PurchaseError('馥郁技能序号被用于不同输入')
                    # 重放不再次播施放、不续Buff、不扣费，也不改变原动作游标。
                    return self._snapshot(value, now)
                grants = owned(self.c.profile, proposed, now)
                if sid not in grants:
                    raise PurchaseError('当前有效馥郁装备未授予该原技能')
                if (request['selected_target_id'] or request['target_type'] not in (3, 6)
                        or request['interact_positions']):
                    raise PurchaseError('当前仅接通无所选目标的原范围施放')
                if not all(math.isfinite(request[k]) for k in ('caster_direction', 'caster_level_direction')):
                    raise PurchaseError('馥郁技能朝向无效')
                if len(value['receipts']) >= MAX_RECEIPTS:
                    raise PurchaseError('馥郁技能回执已满')
                row = skill_resources()['rows'][str(sid)]
                binding = cooldown(sid)
                if now < value['cooldowns'].get(str(sid), 0) or any(
                        now < value['gcd'].get(str(g['id']), 0) for g in binding['groups']):
                    raise PurchaseError('馥郁技能尚在原调息中')
                packets = self._advance(value, now)
                self._outgoing(value, row)
                for frame in row['functions']['NeedsStatusFunc']['frames']:
                    if self._condition(frame['conditions'], value['buffs'], row) and any(
                            op['operation_name'] == 'BlockEvent' for op in frame['operations']):
                        raise PurchaseError('不满足该馥郁技能原Buff条件')
                context = self.store.state.travel['instance']
                sample = self.c.dungeon.entry_sample(self.c.npcs.scene, self.store.actor, context['map_id'])
                if sample is None:
                    raise PurchaseError('缺少本人当前原生物理位置')
                if row['original_fields']['m_bNeedStand']:
                    scope = (self.store.actor, context['map_id'], self.c.npcs.scene, context['id'])
                    if not self.c.skill_facts.grounded(scope, sample):
                        raise PurchaseError('该原技能需要已核实的站立状态')
                current, maximum = proposed.powers[1]
                if current < row['costMP']:
                    raise PurchaseError('馥郁技能内息不足')
                if value['pending'] is not None:
                    old = skill_resources()['rows'][str(value['pending']['root'])]
                    if not old['original_fields']['m_bCastInterruptable']:
                        raise PurchaseError('当前原动作不可打断')
                    packets.extend(clear(value, self.store.actor))
                if row['costMP']:
                    proposed.powers[1] = (current - row['costMP'], maximum)
                    packets.append(build_unit_powers(self.store.actor, powers={1: proposed.powers[1]}))
                value['cooldowns'][str(sid)] = now + binding['native_cd_ms']
                from cooldown_protocol import CooldownRow, build_cooldown_instance
                groups = []
                for group in binding['groups']:
                    if group['duration_ms']:
                        value['gcd'][str(group['id'])] = now + group['duration_ms']
                        groups.append(CooldownRow(0, group['id'], group['duration_ms'], group['duration_ms']))
                value['receipts'][token] = dict(request_sha256=digest, spell=sid, flow=flow,
                                               sequence=request['sequence_id'], at=now)
                value['pending'] = dict(token=token, root=sid, source_guid=min(grants[sid]), at=now, cursor=0)
                packets.append(build_cast_visual_probe(sid, self.store.actor, flow, routine=0x101,
                                                       caster_direction=request['caster_direction']))
                packets.extend(self._advance(value, now))
                if binding['native_cd_ms']:
                    packets.append(build_skill_cooldown(binding))
                if groups:
                    packets.append(build_cooldown_instance(groups))
                from native_fybattle_backend import validate_state
                validate_state(state)
                self.service.backend._commit(proposed, extra_packets=packets)
                self.service.mall._restore()
                self.service.emit('fybattle_original_area_cast_saved', actor=self.store.actor, skill=sid)
                return self.service.backend.last_packets
        except (PurchaseError, ValueError, OSError) as error:
            self.service.emit('fybattle_skill_rejected', actor=self.store.actor, skill=sid, reason=str(error))
            return [build_cast_failure(sid, flow)]

    def poll(self):
        context = self.store.state.travel['instance']
        if not is_context(context) or context['phase'] != 'active' or not self.c.scene_ready:
            return []
        original = self.service.backend._state()
        if original['version'] != 3:
            return []
        now = round(self.store.wall_clock() * 1000)
        value = original['combat']
        active = owned(self.c.profile, self.store.state, now)
        pending = value['pending']
        revoked = (self.store.state.powers[0][0] <= 0 or pending is not None
            and pending['source_guid'] not in active.get(pending['root'], ()))
        due = any(now >= buff['until'] or buff['source_guid'] not in active.get(buff['root'], ())
                  for buff in value['buffs'].values())
        pending_due = False
        if pending is not None:
            compiled = plan(pending['root'])
            cursor = pending['cursor']
            pending_due = (cursor < len(compiled['events'])
                and now >= pending['at'] + compiled['events'][cursor][0]
                or now >= pending['at'] + compiled['duration_ms'])
        if not revoked and not due and not pending_due:
            return []
        with transaction_lock(self.store):
            self.store.assert_current_save()
            proposed = deepcopy(self.store.state)
            value = proposed.identity['activities']['fybattle']['combat']
            if revoked:
                packets = clear(value, self.store.actor)
            else:
                packets = self._advance(value, now)
                for serial, buff in list(value['buffs'].items()):
                    if buff['source_guid'] not in active.get(buff['root'], ()):
                        packets.append(build_buff_remove(self.store.actor, buff['id'], int(serial)))
                        del value['buffs'][serial]
            validate(value)
            if value == original['combat']:
                return []
            self.service.backend._commit(proposed, extra_packets=packets)
            return self.service.backend.last_packets


def guard_request(c, mid, inner):
    if c.fybattle is None:
        return None
    return c.fybattle.combat.guard_request(mid, inner)
