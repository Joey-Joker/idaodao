"""原请求收到时的原生观测；不是插值姿态、职业状态或动作权限。"""
import copy
from dataclasses import dataclass
import hashlib
import math
import pickle
from weakref import WeakKeyDictionary, WeakValueDictionary, ref

from native_action_boundary import RequestBoundary, PollBoundary
from native_air_fact import project as project_air
from native_facing_fact import project as project_facing
from native_follow_mode_fact import project as project_follow
from native_skill_facts import SkillFacts
from npc_terrain import TerrainBridge

_SEAL = object()
_ISSUED = WeakValueDictionary()
_CAPTURED = WeakKeyDictionary()


def _scope(runtime):
    return (runtime.mall.actor, runtime.context['map_id'], runtime.c.npcs.scene, runtime.context['id'])


def _validate_boundary(runtime, boundary):
    if type(boundary) is RequestBoundary:
        return boundary.validate_request(runtime.c, int.from_bytes(boundary.inner[4:8], 'big'), boundary.inner)
    if type(boundary) is PollBoundary:
        return boundary.validate(runtime.document_mechanics)
    raise ValueError('动作观测要求原完整帧或原自主调度凭据')


@dataclass(frozen=True, eq=False)
class ActionObservation:
    _seal: object
    runtime: object
    entry: object
    boundary: RequestBoundary | PollBoundary
    scope: tuple
    entry_lifetime: tuple
    terrain: TerrainBridge
    history: object
    history_epoch: int | None
    history_nonce: str | None
    available: bool
    reason: str
    sample_received_ns: int | None
    _payload: bytes
    _ground_proof: bytes
    _facts: bytes
    signature: str

    def __deepcopy__(self, memo):
        return self

    def _digest(self):
        return hashlib.sha256(pickle.dumps((
            id(self.runtime), id(self.entry), id(self.boundary), self.scope, self.entry_lifetime,
            id(self.terrain), id(self.history), self.history_epoch, self.history_nonce,
            self.available, self.reason, self.sample_received_ns, self._payload,
            self._ground_proof, self._facts), protocol=5)).hexdigest()

    def validate(self, runtime, boundary):
        if (self._seal is not _SEAL or _ISSUED.get(id(self)) is not self
                or self.runtime is not runtime or self.boundary is not boundary
                or self._digest() != self.signature):
            raise ValueError('动作观测不属于原接收记录或记录已改变')
        _validate_boundary(runtime, boundary)
        if (not runtime.active() or _scope(runtime) != self.scope
                or runtime.c.active[0].entry_skills is not self.entry
                or runtime.terrain is not self.terrain):
            raise ValueError('动作观测的原角色或场景已失效')
        with self.terrain.lock:
            history = self.terrain.player_history
            if (history is not self.history or self.terrain.history_nonce != self.history_nonce
                    or (history is not None and history.epoch != self.history_epoch)):
                raise ValueError('动作观测的位置来源代际已失效')
        return self

    def facts(self):
        self.validate(self.runtime, self.boundary)
        # 观测时间、位置单独返回；调用方不得冒称为边界插值位置的原生事实。
        return pickle.loads(self._facts)


def capture(runtime, boundary):
    _validate_boundary(runtime, boundary)
    if boundary in _CAPTURED:
        prior = _CAPTURED[boundary]()
        if prior is None:
            raise ValueError('原动作观测已释放，不能用新样本补录旧请求')
        return prior.validate(runtime, boundary)
    if not runtime.active():
        raise ValueError('动作观测要求已加载的原话本场景')
    entry = runtime.c.active[0].entry_skills
    scope = _scope(runtime)
    terrain = runtime.terrain
    if type(terrain) is not TerrainBridge:
        raise ValueError('动作观测要求原地形接收桥')
    with terrain.lock:
        if terrain.context != terrain._context(scope[2], scope[0], scope[1]):
            raise ValueError('动作观测的原地形场景不符')
        latest = copy.deepcopy(terrain.latest_player)
        history = terrain.player_history
        epoch = history.epoch if history is not None else None
        nonce = terrain.history_nonce
    skill_facts = runtime.c.skill_facts
    if skill_facts is not None and type(skill_facts) is not SkillFacts:
        raise ValueError('动作地面观测要求原事实owner')
    proof = copy.deepcopy(skill_facts.proof) if skill_facts is not None else None
    received_ns = None if latest is None else round(latest[0] * 1_000_000_000)
    reason = ('no-sample' if latest is None else
              'sample-after-request' if received_ns > boundary.received_ns else
              'stale-at-request' if boundary.received_ns - received_ns > 1_000_000_000 else '')
    payload = None if latest is None else latest[1]
    facts = dict(available=not reason, reason=reason, request_received_ns=boundary.received_ns,
                 sample_received_ns=received_ns, observed_position=None, values={},
                 ground_proof_at_ns=None, policy='original-observation-at-request;not-interpolated-pose')
    if not reason:
        context = dict(scope=scope)
        context = project_follow(project_facing(project_air(context, payload), payload), payload)
        context.pop('scope')
        context['native_status'] = copy.deepcopy(payload.get('native_status', {}))
        context['native_position_sequence'] = payload.get('placement_sequence', 0)
        if skill_facts is not None:
            context['native_grounded'] = False
            context['native_height'] = None
            if proof is not None:
                proof_at = round(proof['at'] * 1_000_000_000)
                facts['ground_proof_at_ns'] = proof_at
                if (proof['scope'] == scope and 0 <= boundary.received_ns - proof_at <= 1_500_000_000
                        and payload['position'][3] == proof['sample']['position'][3]
                        and math.dist(payload['physical_position'], proof['sample']['physical_position']) <= 40):
                    context['native_grounded'] = bool(proof['grounded'])
                    context['native_height'] = max(0., payload['physical_position'][2] - proof['ground_z'])
        facts['observed_position'] = tuple(payload['physical_position']) + (payload['position'][3],)
        facts['values'] = context
    result = ActionObservation(
        _SEAL, runtime, entry, boundary, scope,
        (entry.scope, entry.generation, entry.cancellation_serial), terrain, history, epoch, nonce,
        not reason, reason, received_ns, pickle.dumps(payload, protocol=5),
        pickle.dumps(proof, protocol=5), pickle.dumps(facts, protocol=5), '')
    object.__setattr__(result, 'signature', result._digest())
    _ISSUED[id(result)] = result
    _CAPTURED[boundary] = ref(result)
    return result
