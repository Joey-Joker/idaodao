"""原驱影 root 付款与单 job 发放、一次 Store 和完整安装凭据。"""
import copy
from dataclasses import dataclass
import hashlib
import pickle
from weakref import WeakValueDictionary

from native_career_action_read import active
from native_career_lifecycle import runtime_stamp
from native_entry_action_phase import _expanded_stamp
import native_career_driver_parent as driver

_SEAL = object()
_COMPLETED = WeakValueDictionary()


def _digest(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


def _job(job):
    fields = dict(job)
    for key in ('spec', 'retreat'):
        if key in fields:
            fields[key] = id(fields[key])
    return id(job), copy.deepcopy(fields)


def _budget(service):
    value = service.active
    if value is not None:
        fields = dict(value, owner=id(value['owner']), window=id(value['window']),
                      pending=None if value['pending'] is None else _job(value['pending']))
        if 'retreat' in fields:
            fields['retreat'] = dict(fields['retreat'], terrain=id(fields['retreat']['terrain']))
        value = id(value), copy.deepcopy(fields)
    return dict(paid=id(service.paid), window=id(service.window), marker=service.marker,
        active=value, issued=tuple((raw, _job(job)) for raw, job in service.issued.items()),
        flow=service.flow_serial, seen=copy.deepcopy(service.seen))


def _state(action, *, include_driver=True):
    from native_career_event_read import _headers
    from native_dungeon_units import rows
    owner, entry = action.owner, action.entry
    lifecycle = _expanded_stamp(runtime_stamp(entry))
    if not include_driver:
        del lifecycle['driver']
    return _digest((vars(owner.store.state), entry.state, entry.scope,
        entry.generation, entry.serial, lifecycle, _headers(owner, entry),
        owner.effect.powers, owner.cooldowns, owner.rng.getstate(), owner.next_stage,
        tuple((actor, id(node), node) for actor, node in rows(owner))))


def _snapshot(service):
    a = service.active
    return (service.paid, service.window, service.marker, a,
            None if a is None else dict(a), dict(service.issued), service.flow_serial,
            None if a is None or 'retreat' not in a else dict(a['retreat']))


def _restore(service, snapshot):
    service.paid, service.window, service.marker, service.active, fields, issued, service.flow_serial, retreat = snapshot
    if service.active is not None:
        service.active.clear()
        service.active.update(fields)
        if retreat is not None:
            service.active['retreat'].clear()
            service.active['retreat'].update(retreat)
    service.issued.clear()
    service.issued.update(issued)


@dataclass(frozen=True, eq=False)
class Completed:
    seal: object
    action: object
    service: object
    source: object
    kind: str
    before_budget: dict
    after_budget: dict
    before_state: str
    after_state: str
    after_store: object
    proof: object
    job: object
    receipt: object
    quotes: tuple
    packets: tuple
    root: object
    signature: str

    @property
    def committed(self):
        return self.kind in ('root', 'hit')

    def __deepcopy__(self, memo):
        return self

    def digest(self):
        return _digest((id(self.action), id(self.service), id(self.source), self.kind,
            self.before_budget, self.after_budget, self.before_state, self.after_state,
            id(self.after_store), id(self.proof), id(self.job), self.receipt,
            self.quotes, self.packets, self.root))

    def validate(self, action):
        owner, entry, service = action.owner, action.entry, self.service
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.signature != self.digest()
                or driver._service(entry) is not service or service.e is not entry
                or service.paid is not self.source or _budget(service) != self.after_budget
                or owner.store.state is not self.after_store or _state(action) != self.after_state):
            raise ValueError('驱影原动作、job 或完成安装状态已变化')
        action.boundary.validate(owner.document_mechanics)
        paid = self.source
        if paid is not None:
            from native_career_cast_bridge import Commit, _SEAL as seal, _payload
            source = paid.source
            if (paid.seal is not driver._SEAL or paid.entry is not entry or paid.owner is not owner
                    or type(source) is not Commit or source.seal is not seal
                    or source.cast is not paid.plan['_career_cast']
                    or source.cast.owner is not owner or source.cast.controller is not entry
                    or source.cast.payload_sha256 != _payload(source.cast)
                    or source.action.token not in entry._career_action_installed):
                raise ValueError('驱影须来自原已提交 parent 付款')
        if self.kind == 'root':
            self._validate_root(action)
        elif self.kind == 'hit':
            from native_career_phase_bridge import Commit, _SEAL as seal
            from native_career_action_owner import _fingerprint
            p, job, a = self.proof, self.job, service.active
            if (type(p) is not Commit or p.seal is not seal or p.store is not self.after_store
                    or p.phase.owner is not owner or p.phase.controller is not entry
                    or p.action.action_read is not action
                    or p.action.payload_sha256 != _fingerprint(p.action)
                    or p.action.before_state != action.before.before_state
                    or vars(p.action.before_store) != vars(action.before.before_store)
                    or p.phase.facts['now'] != action.at or p.phase.scope != action.scope
                    or entry._career_action_installed.get(p.action.token) is not True
                    or self.after_store is action.before.before_store or a is None
                    or a['window'].paid is not paid
                    or job['spec'] is not a['window'].specs[job['ordinal'] - 1]
                    or p.phase.issued != dict(root=driver.ROOT, flow=a['flow'],
                        generation=a['generation'], ordinal=job['ordinal'],
                        skill=job['spec'].leaf, kind='dedicated')):
                raise ValueError('驱影单次 phase/Store 未完整安装')
            key = (paid.root if a['window'].automatic else driver.ROOT, a['flow'])
            cast = owner.casts.get(key)
            if cast is None or cast.get('charged') is not True or cast.get('accepted') is not True:
                raise ValueError('驱影原付款 cast 已失效')
            expected = copy.deepcopy(self.before_budget)
            fields = expected['active'][1]
            if fields['index'] + 1 != job['ordinal'] or fields['pending'] != _job(job):
                raise ValueError('驱影不得跳段或重复消费预算')
            fields['index'] += 1
            delay = a['window'].specs[fields['index']].delay / 1000 if fields['index'] < len(a['window'].specs) else 0
            fields.update(pending=None, next_at=action.at + job['spec'].hold + delay)
            from native_dungeon_units import position
            from native_zhenwu_driver_visuals import stage_packets
            from types import SimpleNamespace
            targets = []
            for quote in self.quotes:
                node, original = action.before.targets[quote['target']]
                physical, wire = position(original, action.at)
                if quote['generation'] != id(node) or tuple(quote['expected_position']) != physical:
                    raise ValueError('驱影阶段目标代次或原位置已变化')
                targets.append(SimpleNamespace(actor=quote['target'], physical=physical, wire=wire))
            if paid.root == 18108001 and 'heguang_pojun_geometry' not in fields:
                anchor = action.before.targets.get(a['window'].target)
                if anchor is not None and id(anchor[0]) == a['window'].target_generation and anchor[1]['hp'][0] > 0:
                    fields['center'] = position(anchor[1], action.at)[0]
            if 'heguang_pojun_geometry' not in fields:
                presentation = dict(fields, window=a['window'])
                visuals = stage_packets(entry, presentation, job, targets)
                if tuple(visuals) != self.packets[:len(visuals)]:
                    raise ValueError('驱影原影子阶段反馈未完整安装')
                fields.update(shadow_wire=presentation['shadow_wire'],
                              shadow_position=presentation['shadow_position'])
            done = service.issued.get(job['raw'])
            if done != dict(done=True, raw=job['raw']):
                raise ValueError('驱影原 issued job 未退休')
            issued = dict(expected['issued'])
            issued[job['raw']] = _job(done)
            expected['issued'] = tuple(issued.items())[-512:]
            if expected != self.after_budget:
                raise ValueError('驱影阶段改变了单 job 以外的服务状态')
            if (self.receipt != 'driver-phase:' + driver._hash((action.scope, a['generation'], a['flow'], job['ordinal']))
                    or self.receipt not in owner.context['casts']
                    or entry.state != p.action.state or owner.rng.getstate() != p.action.rng_after):
                raise ValueError('驱影原 Entry、随机源或存档凭据未安装')
            powers = copy.deepcopy(action.before.before_effect)
            powers.update(self.after_store.powers)
            powers.update(p.changes)
            if owner.effect.powers != powers:
                raise ValueError('驱影原资源未完整安装')
            from native_dungeon_units import rows
            targets = dict(rows(owner))
            for quote in self.quotes:
                actor, plan = quote['target'], quote['damage_plan']
                if (targets[actor]['hp'] != tuple(plan['new_hp'])
                        or self.after_store.travel['instance']['hp'][str(actor)] != list(plan['new_hp'])):
                    raise ValueError('驱影原目标 HP 未完整安装')
        elif (self.proof is not None or self.after_store is not action.before.before_store
                or _state(action, include_driver=False) != self.before_state):
            raise ValueError('驱影等待或取消混入 Store、目标或其他 Entry 变化')
        else:
            action.before.validate()
        return self

    def _validate_root(self, action):
        from native_career_action_owner import ActionsProposal, _SEAL as seal, _fingerprint
        from native_basic_attacks import interrupt
        from native_dungeon_units import rows
        owner, entry, service = action.owner, action.entry, self.service
        p, cast, root, owned = self.proof, self.job, self.root, service.active
        if (type(p) is not ActionsProposal or p.seal is not seal or p.action_read is not action
                or p.owner is not owner or p.controller is not entry or p.scope != action.scope
                or p.generation != action.before.lifetime[1] or p.position != action.position
                or p.payload_sha256 != _fingerprint(p) or p.before_state != action.before.before_state
                or vars(p.before_store) != vars(action.before.before_store)
                or vars(self.after_store) != vars(p.after_store_state)
                or self.after_store is action.before.before_store
                or entry._career_action_installed.get(p.token) is not True or owned is None):
            raise ValueError('驱影 root 原付款提案与单次 Store 未完整安装')
        window = owned['window']
        key = (driver.ROOT, root['flow'])
        if (id(window) != self.before_budget['window'] or window.paid is not self.source
                or window.automatic or action.at >= window.until
                or owner.casts.get(key) is not cast or cast != root['cast']
                or self.receipt != 'driver-root:' + driver._hash((action.scope, root['flow'],
                    p.generation + 1, self.source.root, self.source.flow))
                or self.receipt not in owner.context['casts']):
            raise ValueError('驱影 root 须来自同窗口、请求和已付款 cast')
        expected = copy.deepcopy(self.before_budget)
        fields = copy.deepcopy(root['active'])
        if 'retreat' in owned:
            retreat = owned['retreat']
            if (self.source.root not in driver.RETREAT_PARENTS or retreat['terrain'] is not owner.terrain
                    or retreat['origin'] != action.position):
                raise ValueError('驱影 root 撤退查询不属于原动作')
            fields['retreat'] = dict(retreat, terrain=id(retreat['terrain']))
        issued = service.issued.get(root['ack'])
        if (issued is None or set(issued) != {'root', 'raw', 'presentation'}
                or issued['root'] is not True or issued['raw'] != root['ack']):
            raise ValueError('驱影 root 原确认包未发放')
        expected.update(window=id(None), marker=None, active=(id(owned), fields))
        jobs = dict(expected['issued'])
        jobs[root['ack']] = _job(issued)
        expected['issued'] = tuple(jobs.items())
        if expected != self.after_budget:
            raise ValueError('驱影 root 改变了原窗口和新预算以外的服务状态')
        state = copy.deepcopy(p.state)
        interrupt(state)
        if (entry.state != state or entry.generation != p.generation + 1 or entry.scope != p.scope
                or entry.serial != p.primitive.after_serial or entry.pending is not None
                or (entry.cancellation_serial, entry.interruption_serial) != root['cancellation']
                or tuple((raw, id(job), job) for raw, job in entry.issued.items()) != root['issued']):
            raise ValueError('驱影 root 原 Entry 取消与代次未完整安装')
        powers = copy.deepcopy(action.before.before_effect)
        powers.update(self.after_store.powers)
        powers.update(root['changes'])
        powers.update(dict(p.power_changes))
        cooldowns = copy.deepcopy(action.before.before_cooldowns)
        cooldowns.update(dict(p.primitive.cooldown_after))
        cooldowns.update(root['cooldown'])
        rng = p.rng_after if p.rng_after is not None else root['rng']
        if owner.effect.powers != powers or owner.cooldowns != cooldowns or owner.rng.getstate() != rng:
            raise ValueError('驱影 root 原资源或冷却未完整安装')
        nodes = dict(rows(owner))
        for actor, node in p.private_nodes:
            if nodes[actor]['hp'] != node['hp'] or id(nodes[actor]) != id(action.before.targets[actor][0]):
                raise ValueError('驱影 root 目标 HP 或身份未完整安装')


def _complete(action, service, kind, before, budget, *, proof=None, job=None,
              receipt=None, quotes=(), packets=(), root=None):
    result = Completed(_SEAL, action, service, service.paid, kind, budget,
        _budget(service), before, _state(action), action.owner.store.state,
        proof, job, receipt, tuple(copy.deepcopy(quotes)), tuple(packets), root, '')
    object.__setattr__(result, 'signature', result.digest())
    _COMPLETED[id(result)] = result
    result.validate(action)
    return result


def prepare_root(proposal, service, cast, request, context, target, changes, cdkey, ack):
    action = proposal.action_read
    if action is None:
        return None
    action.validate()
    entry, window = action.entry, service.window
    generation, flow = entry.generation + 1, request['request_flow']
    owned = dict(window=id(window), owner=id(action.owner), flow=flow, generation=generation,
        scope=action.scope, profile=driver.profile_fingerprint(entry.profile),
        direction=request['caster_direction'], index=0,
        next_at=action.at + window.specs[0].delay / 1000, pending=None,
        receipt='driver-root:' + driver._hash((action.scope, flow, generation, window.paid.root, window.paid.flow)),
        center=target.physical if target else window.center, generation_map=copy.deepcopy(cast.get('generation_map')),
        shadow_wire=tuple(context['wire_position']), shadow_position=action.position,
        cancellation=entry.cancellation_serial + 1)
    if cast.get('player_relation') is not None:
        relation = cast['player_relation']
        owned['player_binding'] = (relation.target.token, relation.target_snapshot.entry_id)
    if window.paid.root == 18108001:
        from native_zhenwu_driver_visuals import heguang_start
        from native_player_combat_heguang import pojun_area_enabled
        pojun = pojun_area_enabled(entry.profile)
        if target and not (pojun and window.implicit_target):
            heguang_start(entry, owned, target, flow)
        if pojun:
            from native_player_combat_heguang_driver_area import forward_geometry
            owned['heguang_pojun_geometry'] = forward_geometry(dict(owned, window=window))
    issued = []
    for raw, job in entry.issued.items():
        fields = copy.deepcopy(job)
        if fields['valid']:
            fields['cancel_reason'] = 'description_driver_parent'
        fields['valid'] = False
        issued.append((raw, id(job), fields))
    root = dict(flow=flow, ack=ack, active=owned, issued=tuple(issued),
        cancellation=(entry.cancellation_serial + 1, entry.interruption_serial + 1), rng=action.owner.rng.getstate(),
        cast=dict(copy.deepcopy(cast), charged=True, accepted=True, description_driver=True,
                  dedicated_generation=generation), changes=copy.deepcopy(changes),
        cooldown={cdkey: action.at + driver.skill_metadata(driver.ROOT, entry.profile)['cooldown_ms'] / 1000})
    return action, _state(action), _budget(service), root


def complete_root(completion, service, proposal, cast, receipt, packets):
    action, before, budget, root = completion
    completed = _complete(action, service, 'root', before, budget, proof=proposal,
        job=cast, receipt=receipt, packets=packets, root=root)
    action.record_entry_driver(completed)


def complete_hit(completion, service, owned, job, commit, receipt, quotes, packets):
    action, before, budget = completion
    if service.active is not owned:
        raise ValueError('驱影完成属于其他 active')
    return _complete(action, service, 'hit', before, budget, proof=commit,
                     job=job, receipt=receipt, quotes=quotes, packets=packets)


def _poll_expected(action, service, original, before, raws, retreat_requeries):
    """精确核对原 poll 的窗口回收、撤退或单次发放。"""
    _, window, marker, owned, fields, issued, flow, retreat = original
    expected = copy.deepcopy(before)
    if retreat_requeries:
        job, rebound = retreat_requeries[0]
        from native_career_counter_motion import retreat_points
        import math
        points = retreat_points(action.wire_position, retreat['heading'] + math.pi,
                                f"driver-retreat:{fields['generation']}:{fields['flow']}")
        if (len(retreat_requeries) != 1 or job is not fields['retreat']
                or fields['window'].paid.root != 18101001
                or rebound['origin'] != action.position or rebound['points'] != points
                or set(rebound) != {'origin', 'points', 'ticket'}):
            raise ValueError('驱影撤退重查须来自原 job 与当前动作位置')
        expected['active'][1]['retreat'].update(rebound)
    if window is not None and (action.at >= window.until or action.entry.generation != window.paid.generation
                               or action.entry.scope != window.paid.scope):
        expected.update(window=id(None), marker=None)
    elif owned is not None:
        invalid = ((fields.get('player_binding') or fields['window'].target == 0 or fields['window'].automatic)
                   and action.entry.cancellation_serial != fields['cancellation'])
        invalid |= (action.entry.generation != fields['generation'] or action.entry.scope != fields['scope']
                    or driver.profile_fingerprint(action.entry.profile) != fields['profile'])
        if invalid:
            expected['active'] = None
        else:
            retreat_only = False
            if 'retreat' in fields:
                if 'retreat' not in service.active:
                    retreat_only = True
                    del expected['active'][1]['retreat']
                    if raws:
                        raw, = raws
                        row = service.issued[raw]
                        if row != dict(root=True, presentation=(), retreat=owned):
                            raise ValueError('驱影撤退包须属于原 active')
                        expected['issued'] += ((raw, _job(row)),)
                elif fields['window'].paid.root != 18101001:
                    retreat_only = True
            if not retreat_only and fields['pending'] is None and action.at >= fields['next_at']:
                if fields['index'] >= len(fields['window'].specs):
                    if 'retreat' not in fields:
                        expected['active'] = None
                else:
                    raw, = raws
                    job = service.active['pending']
                    next_flow = (flow + 1) & 65535 or 1
                    expected_fields = dict(raw=raw, spec=fields['window'].specs[fields['index']],
                        ordinal=fields['index'] + 1, wire_flow=next_flow,
                        retry_at=job['retry_at'], attempts=0)
                    from skill_protocol import build_cast_visual_probe
                    expected_raw = build_cast_visual_probe(driver.ROOT, action.entry.actor, next_flow,
                        routine=0x101, caster_direction=fields['direction'])
                    if job != expected_fields or raw != expected_raw or service.issued.get(raw) is not job:
                        raise ValueError('驱影发放须属于原单 job 和剩余系数')
                    expected['active'][1]['pending'] = _job(job)
                    expected['issued'] += ((raw, _job(job)),)
                    expected['flow'] = next_flow
    if _budget(service) != expected:
        raise ValueError('驱影 poll 改变了原窗口或单 job 以外的状态')


def poll(coordinator):
    """一次原 Skills 尾部步骤，返回 (packets, Completed | None)。"""
    action = active(coordinator.dungeon)
    if action is None or action.owner.c is not coordinator:
        raise ValueError('驱影步骤须属于当前阿筑原动作')
    action.before.validate()
    if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
        raise ValueError('驱影步骤之前已有其他生命周期变化')
    service = driver._service(action.entry)
    if service is None:
        return [], None
    if service.paid is not None and service.paid.owner is not action.owner:
        raise ValueError('驱影原付款属于其他 owner')
    original, budget = _snapshot(service), _budget(service)
    before = _state(action, include_driver=False)
    retry = getattr(service, '_action_retry', None)
    service.last_completion = None
    if retry is not None and retry[0] is action.boundary and retry[1] == budget:
        _, _, prepared, raws, retreat_requeries = retry
        _restore(service, prepared)
    else:
        service._action_retry = None
        retreat_requeries = []
        raws = service.poll(single=True, retreat_requeries=retreat_requeries)
        prepared = _snapshot(service)
    _poll_expected(action, service, original, budget, raws, retreat_requeries)
    packets = []
    try:
        if raws:
            raw, = raws
            if driver.owns(action.owner, raw):
                packets.extend(driver.accept(action.owner, raw,
                    completion=(action, before, _budget(service))))
            else:
                packets.append(raw)
    except OSError:
        if action.owner.store.state is not action.before.before_store:
            raise
        # lifecycle_stamp 包含驱影。只撤回本次发放，保留原 job 供同 boundary 重试。
        _restore(service, original)
        service._action_retry = (action.boundary, budget, prepared, raws, retreat_requeries)
        raise
    service._action_retry = None
    receipt = service.last_completion
    if receipt is None and _budget(service) != budget:
        receipt = _complete(action, service, 'poll', before, budget, packets=packets)
    return packets, receipt
