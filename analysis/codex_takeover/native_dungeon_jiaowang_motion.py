"""蛟王击退真实召唤实体：核地形后交回原生命周期与发送确认。"""
from dataclasses import dataclass, replace
import copy
import hashlib
import math

from native_career_state_patch import _freeze

POLICY = 'LOCAL蛟王实体击退450cm已核地形端点同步；原发送确认后更新实体，不宣称原击飞动画'
_SEAL = object()
MAX_AGE = 3.
GROUND_SECONDS = 1.5
MAX_STEP = 80


class StaleDisplacement(ValueError):
    pass


@dataclass(frozen=True)
class Subject:
    kind: str
    service: object
    actor: int
    life: tuple
    position: tuple
    wire: tuple


@dataclass(frozen=True)
class GroundedDisplacement:
    seal: object
    mechanic: object
    subject: Subject
    command: dict
    path: tuple
    wires: tuple
    deadline: float
    signature: str

    @property
    def physical(self): return self.path[-1]

    @property
    def wire(self): return self.wires[-1]

    @property
    def token(self): return 'jiaowang-entity:'+self.command['token']

    def __deepcopy__(self, memo): return self


def _signature(p):
    return hashlib.sha256(repr(_freeze((id(p.mechanic), id(p.subject.service),
        p.subject.kind, p.subject.actor, p.subject.life, p.subject.position,
        p.subject.wire, p.command, p.path, p.wires, p.deadline))).encode()).hexdigest()


def _subject(m, actor):
    c, now = m.r.c, m.r.clock()
    from native_career_sister_owner import SisterOwner
    sister = getattr(c, 'sister_owner', None)
    if type(sister) is SisterOwner:
        row = sister.ledger(); entity = row['entity']
        if entity and entity['actor'] == actor:
            sister._live()
            if row['pending'] or row.get('follow_outbox') or entity['hp'][0] <= 0:
                raise StaleDisplacement('妹妹已退出或有尚未确认的位置命令')
            return Subject('sister', sister, actor,
                (entity['generation'], entity['summoned_at']),
                tuple(entity['position']), tuple(entity['wire']))
    from native_career_puppet_bridge import PuppetBridge, _meta
    puppet = getattr(c, 'puppet_bridge', None)
    if type(puppet) is PuppetBridge and puppet.lifecycle.shadow.actor == actor:
        puppet._live(); entity = puppet.lifecycle.snapshot(now)
        if not entity or not entity['pose_fresh'] or entity['pending'] or entity['mode'] == 'missing' or entity['cosmetic_hidden']:
            raise StaleDisplacement('唐门傀儡已召回、换代或位置未确认')
        pose = _meta(puppet.controller.state)['confirmed']
        if pose['revision'] != entity['revision'] or tuple(pose['wire']) != tuple(entity['position']):
            raise StaleDisplacement('唐门傀儡物理坐标凭据已变化')
        return Subject('puppet', puppet, actor, (entity['revision'], entity['mode']),
            tuple(pose['physical']), tuple(pose['wire']))
    from native_changsheng_shadow_owner import Owner as ShadowOwner
    shadow = getattr(c, '_career_changsheng_shadow_owner', None)
    if type(shadow) is ShadowOwner:
        branch = shadow.base(); entity = branch.get('row')
        if entity and entity['actor'] == actor:
            if branch.get('outbox') or entity['phase'] != 'active' or not entity['transport_confirmed'] or now >= entity['until']:
                raise StaleDisplacement('长生影子已过期或尚未确认')
            return Subject('shadow', shadow, actor,
                (entity['root'], entity['flow'], entity['generation'], entity['source_receipt'], entity['until']),
                tuple(entity['physical']), tuple(entity['wire']))
    from native_career_image_owner import ImageOwner, NS
    image = getattr(c, 'career_image_owner', None)
    if type(image) is ImageOwner:
        image._live(); branch = image.e.state[NS]; entity = branch['entities'].get('dayin')
        if entity and entity['actor'] == actor:
            actual = image.augment(dict(scope=image.scope), purpose='dayin').get('image')
            if branch['outbox'] or actual is None or entity['phase'] != 'active' or now >= entity['until']:
                raise StaleDisplacement('大音幻象已过期、目标换代或尚未确认')
            return Subject('image', image, actor,
                (entity['parent_cast'], entity['revision'], entity['transport_write'], entity['until']),
                tuple(entity['physical']), tuple(entity['wire']))
    raise StaleDisplacement('实际伤害来源实体已不存在或不属于本场')


def _current(m, command, *, after_store=False):
    if not m.active() or command['epoch'] != m.epoch or m.scope() != m.bound_scope:
        raise StaleDisplacement('蛟王场景或机制代次已变化')
    if command not in m.knockbacks or not after_store and not 0 <= m.r.clock()-command['at'] < MAX_AGE:
        raise StaleDisplacement('蛟王原命中击退凭据已消费或过期')
    try:
        subject = _subject(m, command['caster'])
    except ValueError as error:
        raise StaleDisplacement('真实实体生命周期已拒绝本次击退：'+str(error)) from error
    if subject.service.owner is not m.r or subject.service.scope != m.scope():
        raise StaleDisplacement('实体生命周期不属于当前话本owner')
    if subject.position != tuple(command['position']):
        raise StaleDisplacement('实体已离开本次真实命中位置')
    return subject


def validate_grounded(service, proof, *, after_store=False):
    if type(proof) is not GroundedDisplacement or proof.seal is not _SEAL or proof.signature != _signature(proof) or proof.subject.service is not service:
        raise ValueError('蛟王封定实体地形凭据必需')
    if not after_store and proof.mechanic.r.clock() >= proof.deadline or _current(proof.mechanic, proof.command, after_store=after_store) != proof.subject:
        raise StaleDisplacement('蛟王实体击退地形或生命周期已过期')
    return proof


def pending(m):
    return bool(m.knockbacks and m.knockbacks[0]['caster'] != m.r.mall.actor)


def _prepare(subject, proof, draft):
    if subject.kind == 'sister':
        from native_career_sister_follow import driver
        return driver(subject.service).prepare_displacement(proof, store_draft=draft)
    return subject.service.prepare_displacement(proof, store_draft=draft)


def _install(subject, proposal, store):
    service = subject.service
    if subject.kind == 'shadow': return service.install(proposal)
    if subject.kind == 'puppet':
        result = service.install_after_store(proposal, committed_store=store, store_commit_id=proposal.token)
    else: result = service.install_after_store(proposal, committed_store=store)
    return list(result['packets'])


def poll(m):
    if not pending(m):
        m._entity_knockback_ground = None
        return []
    command = m.knockbacks[0]
    try:
        subject = _current(m, command)
        job = getattr(m, '_entity_knockback_ground', None)
        if job is None or job['command'] != command:
            start, origin = subject.position, command['origin']
            dx, dy = start[0]-origin[0], start[1]-origin[1]
            length = math.hypot(dx, dy)
            dx, dy = (dx/length, dy/length) if length else (math.cos(command['facing']), math.sin(command['facing']))
            points = tuple(dict(key=f"jiaowang-entity:{command['token']}:{i}",
                x=round(start[0]+dx*command['distance']*i/3),
                y=round(start[1]+dy*command['distance']*i/3), layer=start[3]) for i in range(4))
            ticket = m.r.terrain.request(m.scope()[2], m.scope()[0], m.scope()[1], list(points), subject.wire[2])
            if not ticket: raise StaleDisplacement('实体击退地形查询未获受理')
            m._entity_knockback_ground = dict(command=copy.deepcopy(command), subject=subject,
                points=points, ticket=ticket, deadline=m.r.clock()+GROUND_SECONDS, proof=None)
            return []
        if subject != job['subject'] or m.r.clock() >= job['deadline']:
            raise StaleDisplacement('实体击退等待地形期间来源已变化或超时')
        proof = job['proof']
        if proof is None:
            answer = m.r.terrain.take(job['ticket'])
            if answer is None: return []
            if type(answer) is not dict or answer.get('scene') != m.scope()[2] or type(answer.get('points')) not in (tuple, list) or len(answer['points']) != 4:
                raise StaleDisplacement('实体击退需要本场四点完整地形')
            rows = {r.get('key'): r for r in answer['points'] if type(r) is dict}
            path, wires, previous = [], [], subject.position[2]
            for q in job['points']:
                row = rows.get(q['key'])
                if not row or row.get('ok') is not True or any(row.get(k) != q[k] for k in ('x', 'y', 'layer')):
                    raise StaleDisplacement('实体击退地形身份或可达性不符')
                z, wz = row.get('physical_z'), row.get('wire_z')
                if any(type(v) not in (int, float) or not math.isfinite(v) for v in (z, wz)) or abs(z-previous) > MAX_STEP:
                    raise StaleDisplacement('实体击退地形高度不可通行')
                path.append((q['x'], q['y'], z, q['layer']))
                wires.append((q['x'], q['y'], round(wz), q['layer'])); previous = z
            proof = GroundedDisplacement(_SEAL, m, subject, copy.deepcopy(command), tuple(path), tuple(wires), job['deadline'], '')
            proof = replace(proof, signature=_signature(proof)); job['proof'] = proof
        validate_grounded(subject.service, proof)
        draft = copy.deepcopy(m.r.store.state)
        casts = draft.travel['instance']['casts']
        if proof.token in casts: raise StaleDisplacement('实体击退已持久化，拒绝再次移动')
        draft.travel['instance']['casts'] = (casts+[proof.token])[-256:]
        proposal = _prepare(subject, proof, draft)
        subject.service.validate(proposal)
    except StaleDisplacement as error:
        m.r.emit('jiaowang_entity_knockback_discarded', actor=command['caster'], reason=str(error), token=command['token'])
        m.knockbacks.pop(0); m._entity_knockback_ground = None
        return []
    # Store失败保留同一命令和已核地形；任何实体状态及出站包尚未安装。
    m.r._commit(proposal.after_store_state)
    packets = _install(subject, proposal, m.r.store.state)
    m.knockbacks.pop(0); m._entity_knockback_ground = None
    m.r.emit('jiaowang_entity_knockback_committed', actor=subject.actor, subject_kind=subject.kind,
        token=command['token'], destination=proof.physical, policy=POLICY, transport_confirmed=False)
    return packets
