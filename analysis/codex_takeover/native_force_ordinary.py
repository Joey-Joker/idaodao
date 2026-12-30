"""普通势力Quest：实际接取、原区域/对话目标、原奖励同事务提交。"""
import copy
import time

import force_ordinary_state as ordinary
import force_ordinary_regions as regions
import quest_protocol as protocol
from native_system_chat import build_system_chat


class ForceOrdinary:
    def __init__(self, coordinator, quick, emit, *, clock=time.time):
        self.c, self.quick, self.emit, self.clock = coordinator, quick, emit, clock
        self.mall, self.role = quick.mall, quick.role
        self.tasks = ordinary.catalog()['tasks']
        self.by_quest = {row['quest_id']: key for key, row in self.tasks.items()}
        self.by_quest.update((step['quest_id'], key) for key, task in self.tasks.items() for step in task['steps'])
        self.unavailable_by_quest = {row['quest_id']: key for key, row in quick.catalog['tasks'].items()
            if key not in self.tasks and row['raw']['iQuestType'] in ('RES_FORCE_TASK_QUEST', 'RES_FORCE_TASK_COMMERCE')}
        self.next_poll = 0
        from force_ordinary_npcs import visible
        self.c.npcs.force_assignment_visible = lambda point: visible(point, self.mall.store.state, self.mall.actor, self.clock())
        from native_force_entities import build_services
        self.entities = build_services(self)
        self._entities_by_map = {}
        for entity in self.entities.values():
            self._entities_by_map.setdefault(entity.data['map_id'], []).append(entity)
        self._active_entities = set()
        self._last_poll_map = None

    def _world(self):
        if (not self.c.scene_ready or self.mall.store.state.travel['pending'] is not None
                or self.mall.store.state.travel['instance'] is not None):
            raise ValueError('请等待普通地图场景加载完成')
        return self.c.travel.location['map_id']

    def _position(self):
        mid = self._world()
        terrain = self.c.npcs.terrain
        if terrain is not None:
            sample = terrain.player_sample(self.c.npcs.scene, self.mall.actor, mid)
            return tuple(sample['position']) if sample else None
        movement = self.c.movement
        return tuple(movement.position) if movement.sampled else None

    def _assigned(self, proposed, key):
        row = proposed.force_calendar['tasks'].get(key)
        if row is None or row['expires'] <= self.clock():
            raise ValueError('当前没有分配这项势力任务，或任务已经过期')
        return row

    def _held(self, proposed, key):
        assignment = self._assigned(proposed, key)
        held = proposed.force_ordinary['accepted'].get(key)
        if held is None or (held['period'], held['expires']) != (assignment['period'], assignment['expires']):
            raise ValueError('尚未接取这项势力任务')
        return held

    def _areas(self, proposed, map_id, position):
        events = []
        for key, held in proposed.force_ordinary['accepted'].items():
            for child, step in zip(held['children'], self.tasks[key]['steps']):
                if not child['accepted_at'] or child['committed_at']:
                    continue
                for local, index in enumerate(step['source_indices']):
                    goal = self.tasks[key]['goals'][index]
                    if (goal['kind'] == 'QRT_ENTER_AREA' and goal['target'] == map_id and not held['counters'][index]
                            and regions.contains(map_id, goal['area_id'], position)):
                        held['counters'][index] = 1
                        events.append((1, (step['quest_id'], local, 1, None)))
        return events

    def observe_movement(self, movement):
        if movement.actor != self.mall.actor:
            raise ValueError('普通势力目标必须来自当前角色移动')
        packets = [p for entity in self.entities.values() for p in entity.observe_movement(movement)]
        if not movement.sampled or not self.mall.store.state.force_ordinary['accepted']:
            return packets
        return [*packets, *self.poll_replies(movement=True)]

    def observe_casts(self, packets):
        return [p for entity in self.entities.values() for p in entity.observe_casts(packets)]

    def poll_replies(self, *, movement=False):
        state = self.mall.store.state
        cur_map = (self.c.travel.location['map_id']
                   if (self.c.scene_ready and state.travel['pending'] is None
                       and state.travel['instance'] is None and self.c.travel is not None)
                   else None)
        if cur_map != self._last_poll_map or cur_map is None:
            self._last_poll_map = cur_map
            candidates = self.entities.values()
        else:
            candidates = set(self._active_entities)
            candidates.update(self._entities_by_map.get(cur_map, ()))
        entity_packets = []
        for entity in candidates:
            entity_packets.extend(entity.poll_replies())
            if entity.context is not None or entity.visible or entity.pending is not None:
                self._active_entities.add(entity)
            else:
                self._active_entities.discard(entity)
        if (not movement and self.clock() < self.next_poll or not self.c.scene_ready
                or state.travel['pending'] is not None
                or state.travel['instance'] is not None):
            return entity_packets
        self.next_poll = self.clock() + 1
        store = self.mall.store
        from native_purchase_store import State as _PurchaseState, _clone_plain
        _FORCE_FIELDS = ('force_calendar', 'actor_activity', 'weekly_calendar',
                         'force_ordinary', 'force_completion', 'cultivation')
        if type(state) is _PurchaseState:
            proposed = _PurchaseState.__new__(_PurchaseState)
            memo = {id(state): proposed}
            for k, v in state.__dict__.items():
                setattr(proposed, k, _clone_plain(v, memo) if k in _FORCE_FIELDS else v)
        else:
            proposed = copy.deepcopy(state)
        try:
            self.quick.prepare(proposed)
            position = self._position()
            events = self._areas(proposed, self.c.travel.location['map_id'], position) if position is not None else []
            if all(getattr(proposed, k) == getattr(state, k) for k in _FORCE_FIELDS):
                return entity_packets
            packets = ([protocol.build_events(events)] if events else []) + [self.quick.snapshot(proposed)]
            store._commit(proposed)
            return [*entity_packets, *packets]
        except (ValueError, OSError) as error:
            self.emit('force_ordinary_poll_failed', actor=self.mall.actor, reason=str(error))
            return entity_packets

    def complete_entity(self, qid, source_index, period, instance):
        key = self.by_quest[qid]
        store = self.mall.store
        proposed = copy.deepcopy(store.state)
        self._world()
        self.quick.prepare(proposed)
        held = self._held(proposed, key)
        step_index = self._step(key, qid)
        child, step = held['children'][step_index], self.tasks[key]['steps'][step_index]
        if held['period'] != period or not child['accepted_at'] or child['committed_at']:
            raise ValueError('机关所属任务桥段已经变化')
        goal = self.tasks[key]['goals'][source_index]
        if goal['kind'] != 'QRT_TRIG_ENTITY':
            raise ValueError('该目标不是原机关触发目标')
        point = self.tasks[key]['entity_points'][str(instance)]
        now_ms = int(self.clock() * 1000)
        if (point['source_index'] != source_index or held['counters'][source_index] >= goal['count']
                or held['entity_ready_at'].get(str(instance), 0) > now_ms):
            raise ValueError('机关目标已经完成或仍在隐藏间隔内')
        held['counters'][source_index] += 1
        held['entity_ready_at'][str(instance)] = now_ms + point['hide_seconds'] * 1000
        packets = [protocol.build_events(((1, (qid, step['source_indices'].index(source_index), held['counters'][source_index], None)),)),
                   *self.quick.progress_packets(proposed)]
        if proposed != store.state:
            store._commit(proposed)
        return packets

    def _step(self, key, qid):
        return next((i for i, step in enumerate(self.tasks[key]['steps']) if step['quest_id'] == qid), None)

    def _accept(self, proposed, key, qid):
        task = self.tasks[key]
        assignment = self._assigned(proposed, key)
        step_index = self._step(key, qid)
        if step_index is not None:
            held = self._held(proposed, key)
            child = held['children'][step_index]
            if child['accepted_at']:
                return False
            if step_index and not held['children'][step_index - 1]['committed_at']:
                raise ValueError('请先完成并提交前一桥段')
            child['accepted_at'] = int(self.clock())
            return True
        if key in proposed.force_ordinary['accepted']:
            return False
        level = self.role['level']
        if level < task['min_level'] or task['max_level'] and level > task['max_level']:
            raise ValueError('未达到这项势力任务的原接取等级')
        position = self._position()
        if position is None:
            raise ValueError('等待当前角色实际位置同步')
        if self.c.travel.location['map_id'] != task['map_id'] or not regions.contains(task['map_id'], task['area_id'], position):
            raise ValueError('请到这项势力任务的原接取区域')
        proposed.force_ordinary['accepted'][key] = dict(task_id=int(key), **assignment, quest_id=task['quest_id'],
            accepted_at=int(self.clock()), level=level, counters=[0] * 8, children=ordinary.child_states(task), entity_ready_at={})
        return True

    def _talk(self, proposed, key, qid, npc, index):
        held = self._held(proposed, key)
        goals = self.tasks[key]['goals']
        step_index = self._step(key, qid)
        if step_index is None:
            raise ValueError('对话必须提交到当前桥段任务')
        step = self.tasks[key]['steps'][step_index]
        child = held['children'][step_index]
        if not child['accepted_at'] or child['committed_at']:
            raise ValueError('尚未接取这段任务，或该桥段已经提交')
        if index not in step['source_indices'] or goals[index]['kind'] != 'QRT_NPC_TALK':
            raise ValueError('对话目标索引不是该任务的原NPC目标')
        # 原action3先发1BEF，再关闭面板；保持当前owned conversation校验。
        if self.c.npcs.talking != npc:
            raise ValueError('请先与该任务NPC进行对话')
        point = self.c.npcs.interaction_point(npc)
        if point is None or self.c.npcs.map_id != self.tasks[key]['map_id'] or point['template_id'] != goals[index]['target']:
            raise ValueError('当前对话NPC或实际交互距离不符')
        held['counters'][index] = 1
        return protocol.build_events(((1, (qid, step['source_indices'].index(index), 1, None)),))

    def _committed(self, proposed, key, qid):
        return ordinary.is_committed(proposed, key, qid)

    def _commit(self, proposed, key, qid):
        task = self.tasks[key]
        held = self._held(proposed, key)
        step_index = self._step(key, qid)
        if step_index is not None:
            child = held['children'][step_index]
            if not child['accepted_at']:
                raise ValueError('尚未接取这段任务')
            if any(held['counters'][i] < task['goals'][i]['count'] for i in task['steps'][step_index]['source_indices']):
                raise ValueError('桥段目标尚未全部完成')
            child['committed_at'] = int(self.clock())
            return
        if any(not child['committed_at'] for child in held['children']):
            raise ValueError('请先完成并提交全部任务桥段')
        progress = proposed.force_ordinary
        if len(progress['history']) >= 4096:
            raise ValueError('普通势力任务回执记录已满')
        self.quick.grant(proposed, task['rewards'], 'ordinary.' + key)
        rounds, guild = self.quick.complete_round(proposed)
        assignment = proposed.force_calendar['tasks'].pop(key)
        row = dict(task_id=int(key), **assignment, quest_id=task['quest_id'], completed_at=int(self.clock()),
                   rounds=rounds, guild_no_recipient=guild)
        progress['history'][f'{key}:{assignment["period"]}'] = row
        progress['finished'][key] = row.copy()
        del progress['accepted'][key]

    def handle_request(self, mid, inner):
        try:
            for entity in self.entities.values():
                entity_result = entity.handle_request(mid, inner)
                if entity_result is not None:
                    if entity.pending is not None:
                        interrupted = [p for other in self.entities.values() if other is not entity for p in other.cancel()]
                        entity_result = [*interrupted, *entity_result]
                    return entity_result
        except ValueError as error:
            self.emit('force_entity_request_rejected', actor=self.mall.actor, reason=str(error))
            return []
        if mid not in (*protocol.REQUEST_IDS, protocol.NPC_TALK_REQ):
            return None
        try:
            if mid == protocol.NPC_TALK_REQ:
                qid, npc, index = protocol.decode_talk(inner, self.mall.actor)
                entry = mask = None
            else:
                _, qid, entry, mask = protocol.decode_request(inner, self.mall.actor)
        except ValueError as error:
            self.emit('force_ordinary_request_rejected', reason=str(error))
            return []
        key = self.by_quest.get(qid)
        unavailable = key is None
        if key is None:
            key = self.unavailable_by_quest.get(qid)
            if key is None:
                return None
        response_id = {protocol.ACCEPT_REQ: protocol.ACCEPT_RSP, protocol.COMMIT_REQ: protocol.COMMIT_RSP,
                       protocol.CANCEL_REQ: protocol.CANCEL_RSP}.get(mid)
        store = self.mall.store
        proposed = copy.deepcopy(store.state)
        try:
            self._world()
            self.quick.prepare(proposed)
            if unavailable:
                self._assigned(proposed, key)
                name = self.quick.catalog['tasks'][key]['raw']['taskName']
                raise ValueError(f'「{name}」暂不支持手动完成，可使用上班族减负令·贰随机完成已分配任务。')
            packets = []
            result = 0
            if mid == protocol.CANCEL_REQ:
                raise ValueError('这项原势力任务不允许放弃')
            if mid != protocol.NPC_TALK_REQ and entry != (0, ()):
                raise ValueError('当前普通势力任务没有减负接取资格，请使用原普通入口')
            if mid == protocol.COMMIT_REQ and mask != 0:
                raise ValueError('这项原势力任务没有可选奖励')
            from native_social import social_lock
            with social_lock(store.path.parent):
                if mid == protocol.ACCEPT_REQ:
                    if not self._accept(proposed, key, qid):
                        # 原1B6D成功会重新初始化并执行acceptEvent，重复接取不能再回成功。
                        result = -1
                        packets.append(build_system_chat('这项任务已经接取，已同步当前进度。', server_time=int(self.clock())))
                elif mid == protocol.COMMIT_REQ:
                    if self._committed(proposed, key, qid):
                        # 原1B81成功同样会执行commitEvent，已提交只回失败和完整权威快照。
                        result = -1
                        packets.append(build_system_chat('这项任务已经提交，已同步完成状态。', server_time=int(self.clock())))
                    else:
                        self._commit(proposed, key, qid)
                else:
                    packets.append(self._talk(proposed, key, qid, npc, index))
                packets.extend(self.quick.progress_packets(proposed))
                if proposed != store.state:
                    store._commit(proposed)
            if mid == protocol.COMMIT_REQ:
                self.mall._restore()
                packets[:0] = [*self.mall.snapshot_packets(), self.mall.money()]
            if response_id is not None:
                packets.insert(0, protocol.build_result(response_id, qid, result))
            self.emit('force_ordinary_request_applied', actor=self.mall.actor, quest=qid, mid=mid)
            return packets
        except (ValueError, OSError) as error:
            self.emit('force_ordinary_rejected', actor=self.mall.actor, quest=qid, mid=mid, reason=str(error))
            return ([protocol.build_result(response_id, qid, -1)] if response_id is not None else []) + [
                build_system_chat('势力任务保存失败，请稍后重试。' if isinstance(error, OSError) else str(error),
                                  server_time=int(self.clock()))] + ([self.quick.snapshot(store.state)] if unavailable else [])
