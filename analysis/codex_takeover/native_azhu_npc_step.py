"""阿筑普通首领 AI 的单步入口与完成凭据。"""
import copy
import hashlib
import math
import pickle
from dataclasses import dataclass, replace
from weakref import WeakValueDictionary

_SEAL = object()
_CAPTURED = WeakValueDictionary()
_COMPLETED = WeakValueDictionary()
KINDS = ('reward', 'position', 'phase', 'engage', 'leash', 'attack', 'walk')


def _digest(value):
    return hashlib.sha256(pickle.dumps(value, protocol=5)).hexdigest()


def _pending(owner):
    pending = owner.pending_height
    if pending is None:
        return None
    return {k: id(v) if k == 'boss' else copy.deepcopy(v) for k, v in pending.items()}


def _state(owner):
    from native_career_lifecycle import runtime_stamp
    from native_dungeon_units import rows
    return _digest((vars(owner.store.state), owner.c.active[0].entry_skills.state,
        runtime_stamp(owner.c.active[0].entry_skills), owner.effect.powers,
        tuple((actor, id(node), node) for actor, node in rows(owner)),
        owner.rng.getstate(), owner.cooldowns, owner.flow, _pending(owner),
        owner.retry_height, owner.dead_at, owner.next_stage))


@dataclass(frozen=True, eq=False)
class Captured:
    seal: object
    owner: object
    boundary: object
    pending: object
    result: object
    payload: bytes
    reward_key: str | None
    signature: str

    def digest(self):
        return _digest((id(self.owner), id(self.boundary), self.pending,
                        id(self.result), self.payload, self.reward_key))

    def validate(self, action):
        if (self.seal is not _SEAL or _CAPTURED.get(id(self)) is not self
                or action.owner is not self.owner or action.boundary is not self.boundary
                or self.signature != self.digest()):
            raise ValueError('追击地面观测不属于本次原动作')
        self.boundary.validate(self.owner.document_mechanics)
        return self

    def take(self, action, request_id):
        self.validate(action)
        if self.pending != _pending(self.owner) or self.pending['id'] != request_id:
            raise ValueError('追击地面请求在原动作之后已更换')
        if self.result is None:
            return None
        terrain = self.owner.terrain
        with terrain.lock:
            if (terrain.results.get(request_id) is not self.result
                    or pickle.dumps(self.result, protocol=5) != self.payload):
                raise ValueError('已捕获的追击地面结果已消费或改变')
            terrain.results.pop(request_id)
            terrain.waiting.pop(request_id, None)
        return pickle.loads(self.payload)


def capture(owner, *, reward_key=None):
    """在锁内先读取已有地面结果，再签发边界，供 Actions 入队。"""
    with owner.terrain.lock:
        pending = _pending(owner)
        result = (owner.terrain.results.get(pending['id'])
                  if pending is not None and pending['kind'] == 'move' else None)
        payload = pickle.dumps(result, protocol=5)
        boundary = owner.c._request_source.poll()
    captured = Captured(_SEAL, owner, boundary, pending, result, payload, reward_key, '')
    captured = replace(captured, signature=captured.digest())
    _CAPTURED[id(captured)] = captured
    return captured


@dataclass(frozen=True, eq=False)
class StepReceipt:
    seal: object
    kind: str
    owner: object
    action: object
    before_store: object
    after_store: object
    before: str
    after: str
    proof: tuple
    captured: object
    reason: str
    signature: str

    def __deepcopy__(self, memo):
        return self

    @property
    def committed(self):
        return self.before_store is not self.after_store

    def digest(self):
        return _digest((self.kind, id(self.owner), id(self.action),
            id(self.before_store), id(self.after_store), self.before, self.after,
            tuple(id(value) for value in self.proof), id(self.captured), self.reason))

    def validate(self, action):
        if (self.seal is not _SEAL or _COMPLETED.get(id(self)) is not self
                or self.action is not action or self.owner is not action.owner
                or self.kind not in KINDS or self.signature != self.digest()
                or action.before.before_store is not self.before_store
                or self.owner.store.state is not self.after_store
                or _state(self.owner) != self.after):
            raise ValueError('首领 AI 步骤的原动作或完整安装状态改变')
        if self.captured is not None:
            self.captured.validate(action)
        if self.committed:
            if self.kind == 'engage':
                from native_dungeon_azhu_combat import validate
                if len(self.proof) != 1 or self.proof[0] not in action.controls:
                    raise ValueError('首领开战缺少原机关提交凭据')
                transition = self.proof[0]
                validate(transition, self.after_store, after_store=True)
                if transition.payload['controls'] != ['engage'] or not self.owner.boss['aggro']:
                    raise ValueError('首领开战尚未完整安装')
            elif self.kind == 'attack':
                if len(self.proof) != 1 or self.proof[0] not in action.incoming:
                    raise ValueError('首领攻击缺少原来袭完整安装凭据')
                from native_career_sister_incoming import Incoming as SisterIncoming
                if type(self.proof[0]) is SisterIncoming:
                    action.validate_sister_incoming(self.proof[0])
            elif self.kind == 'reward':
                key = self.captured.reward_key
                before = self.before_store.travel['dungeons']
                after = self.after_store.travel['dungeons']
                if (key not in before['pending'] or key in after['pending']
                        or after['delivered'].count(key) != 1
                        or self.proof != (key, _digest(before['pending'][key]))
                        or any(self.owner.effect.powers.get(k) != v for k, v in self.after_store.powers.items())):
                    raise ValueError('话本单笔掉落尚未完成原领取与商城恢复')
            else:
                raise ValueError('首领位置、阶段或追击步骤混入存档提交')
        elif self.proof:
            raise ValueError('未提交首领步骤持有其他提交凭据')
        return self


def run(owner, kind, *, action, captured=None):
    """每次只调用一个原 owner。调用方须 record_npc_step 后才能接力。"""
    from native_career_action_read import active
    from native_career_lifecycle import runtime_stamp
    from native_dungeon_azhu import Azhu
    if (action is None or kind not in KINDS or active(owner) is not action
            or type(owner.document_mechanics) is not Azhu):
        raise ValueError('阿筑首领步骤须绑定当前原动作')
    action.before.validate()
    if runtime_stamp(action.entry) != action.before.lifecycle_stamp:
        raise ValueError('首领步骤之前已有未认证的职业变更')
    if captured is not None:
        captured.validate(action)
    if kind == 'walk' and captured is None:
        raise ValueError('追击步骤须在入队前捕获地面结果和动作边界')
    before_store = owner.store.state
    before = _state(owner)
    controls, incoming = len(action.controls), len(action.incoming)
    packets, reason = _run(owner, kind, action, captured)
    proof = tuple(action.controls[controls:] + action.incoming[incoming:])
    if kind == 'reward' and before_store is not owner.store.state:
        key = captured.reward_key
        proof = (key, _digest(before_store.travel['dungeons']['pending'][key]))
    receipt = StepReceipt(_SEAL, kind, owner, action, before_store, owner.store.state,
                          before, _state(owner), proof, captured, reason, '')
    receipt = replace(receipt, signature=receipt.digest())
    _COMPLETED[id(receipt)] = receipt
    receipt.validate(action)
    return packets, receipt


def _run(owner, kind, action, captured):
    b = owner.boss
    if (not owner.document_mechanics.active() or b is None or b['hp'][0] <= 0
            or owner.store.state.powers[0][0] <= 0):
        return [], 'inactive'
    if kind == 'reward':
        import dungeon_journal
        if captured is None or captured.reward_key is None:
            raise ValueError('领取掉落须捕获本笔奖励标识')
        key = captured.reward_key
        pending = owner.store.state.travel.get('dungeons', {}).get('pending', {})
        claimed = dungeon_journal.claim(owner.store, limit=1, only=key) if key in pending else []
        return owner._reward_packets(claimed), ''
    position = action.position
    target, _ = action.target_position(b)
    attrs = b['row']['original_definition']['attributes']
    aim = None
    hub = None
    if b['aggro'] and kind in ('leash', 'attack', 'walk'):
        from native_azhu_party_history import owner_hub
        from native_azhu_shared_incoming import select
        hub = owner_hub(owner)
        if hub is not None:
            aim = select(action, hub)
            if aim is None and kind != 'leash':
                return [], 'no-party-target'
            if aim is not None:
                position = aim.position
    if kind == 'leash':
        leash = max(3000, int(attrs.get('nChaseRange', 8000)))
        outside = b['aggro'] and math.dist(
            position[:3], b.get('leash_center', b['spawn_physical'])[:3]) > leash
        return [], 'leash' if outside else ''
    intro = owner.intros
    cue = intro.cue if intro is not None else None
    if cue is not None and cue['row']['boss_id'] == b['row']['boss_id']:
        if (intro.life.ai_blocked(b['row']['boss_id']) or action.at < intro.release_at
                or cue['pending'] and math.dist(position[:3], target[:3]) <= 3500):
            return [], 'introduction'
    # 这些异步 owner 必须先由各自单步调度完成；本步骤不消费其地面回复。
    if kind != 'attack' and getattr(owner, '_career_target_incoming_pending', None) is not None:
        return [], 'target-incoming-pending'
    if kind != 'attack' and (getattr(action.entry, '_career_counter_ground', None) is not None
            or getattr(action.entry, '_wudu_baohun_incoming_ground', None) is not None):
        return [], 'counter-ground-pending'
    from native_career_target_runtime import blocks_ai
    if blocks_ai(owner, action.entry, b['actor']):
        owner._cancel_walk_query()
        return [], 'target-motion'
    now = action.at
    if kind == 'position':
        step = b['step']
        if step is None:
            return [], ''
        physical, wire = action.target_position(b)
        b['physical'] = physical
        if 'wires' in step or now >= step['end_at']:
            b['wire'] = wire
        if now >= step['end_at']:
            b['step'] = None
            if 'career_gather_direction' in step:
                from native_dungeon_packets import build_npc_stop
                return [build_npc_stop(b['actor'], b['wire'], step['career_gather_direction'])], ''
        return [], ''
    if kind == 'phase':
        return owner._phase_packets(), ''
    distance = math.dist(position[:3], target[:3])
    if kind == 'engage':
        if action.entry.controlled(b['actor'], include_npc_suppression=False):
            return [], 'controlled'
        if not b['aggro'] and distance <= max(1000, int(attrs.get('nAlertRange', 1000))):
            return owner.azhu_engage(), ''
        return [], ''
    if not b['aggro']:
        return [], 'not-engaged'
    leash = max(3000, int(attrs.get('nChaseRange', 8000)))
    if math.dist(position[:3], b.get('leash_center', b['spawn_physical'])[:3]) > leash:
        return [], 'leash'
    if action.entry.controlled(b['actor'], include_npc_suppression=False):
        owner._cancel_walk_query()
        return (owner._interrupt_boss_stage(b, now) if kind == 'attack' else []), 'controlled'
    if b['step'] is not None and 'career_gather_direction' in b['step']:
        return [], 'gather-motion'
    from native_dungeon_mechanics import holding
    if holding(owner):
        return [], 'mechanic-holding'
    if kind == 'attack':
        _, maximum_reach, _ = owner._attack_spacing(distance)
        if now < b['next_attack'] or (b.get('battle_sequence') is None
                and (b['step'] is not None or distance > maximum_reach)):
            return [], ''
        remote = aim if aim is not None and aim.target is not hub.owner else None
        packets = owner._attack(position, azhu_aim=remote)
        if packets or b.get('battle_sequence') is not None or (remote is not None and hub.owner.incoming is not None):
            owner._cancel_walk_query()
        return packets, ''
    if b.get('battle_sequence') is not None:
        owner._cancel_walk_query()
        return [], 'attack-sequence'
    return owner._walk(b, position, action.entry, now, ground=captured, azhu_aim=aim), ''


def finish_lifecycle(relay):
    """Actions 在 perform 后、接力前调用。None 表示继续，列表表示结束旧场。"""
    from native_career_action_read import ActionRelay, active
    if type(relay) is not ActionRelay:
        raise ValueError('阿筑脱战必须持有原动作完成接力')
    action = relay.action
    receipt = next((r for r in action.npc_steps if r.kind == 'leash' and r.reason == 'leash'), None)
    if receipt is None:
        return None
    owner = action.owner
    relay.validate(action.previous, owner, action.entry, relay.snapshot.context)
    if active(owner) is not None:
        raise ValueError('阿筑脱战重建历史须在原动作完成后执行')
    receipt.validate(action)
    return owner._reset_leash(action.position)


def steps(coordinator):
    """替换活场原 dungeon.poll_replies 槽位，逐个提交可恢复的 Actions 步骤。"""
    from native_azhu_scheduler import Step
    owner = coordinator.dungeon
    from native_azhu_party_receiver import Receiver
    if type(owner.document_mechanics)is Receiver:
        yield from owner.barrier.sync()
        return
    if owner.clock() >= owner.claim_at:
        pending = owner.store.state.travel.get('dungeons', {}).get('pending', {})
        for key in tuple(pending)[:8]:
            captured = capture(owner, reward_key=key)
            yield Step('npc_step', args=('reward', captured), boundary=captured.boundary)
        owner.claim_at = owner.clock()+2
        yield from owner._reward_packets([])
    # 演出只有表现状态和原桥消息，使用当前原轮询时刻，不改变战斗存档。
    if owner.intros is not None:
        yield from owner.intros.poll()
    from native_career_target_motion_bridge import ATTR as target_motion_attr
    for bridge in tuple(getattr(coordinator.active[0].entry_skills,target_motion_attr,{}).values()):
        if bridge.owner is owner and bridge.service.active:
            yield Step('target_motion',args=(bridge,))
    for kind in ('phase', 'position', 'engage', 'leash'):
        if kind == 'engage':
            from native_entry_feique_action import steps as feique_steps
            yield from feique_steps(coordinator)
        captured = capture(owner)
        yield Step('npc_step', args=(kind, captured), boundary=captured.boundary)
    before_flow = owner.flow
    captured = capture(owner)
    yield Step('npc_step', args=('attack', captured), boundary=captured.boundary)
    # 原攻击已发包或打开施法序列时，本轮不再追击。
    if (owner.flow == before_flow and owner.boss.get('battle_sequence') is None
            and (coordinator.shared_npc is None or coordinator.shared_npc.incoming is None)):
        captured = capture(owner)
        yield Step('npc_step', args=('walk', captured), boundary=captured.boundary)
    yield from owner.barrier.sync()
