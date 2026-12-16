"""蛟王已提交正面命中/实际冲撞的玩家击退，复用来袭控制事务。"""
import math

from native_dungeon_control import AwaitGround, HitControl


def control_proposal(m, environment, plan, incoming, position):
    environment.validate()
    job = m.jobs[environment.job_id]
    if job['kind'] not in ('charge', 'front') or not any(h['hit'] for h in plan['hits']) or plan['killed']:
        return None
    r = m.r
    for stage in incoming.stages:
        modifiers = getattr(stage.transition, 'modifiers', {})
        if modifiers.get('immune_control') or modifiers.get('immune_all'):
            return None
        from native_career_incoming import Controller
        if type(stage.controller) is Controller and any(a['kind'] in ('cancel_incoming_control', 'prevent_control') for a in stage.transition.batch.actions):
            return None
    entry = getattr(r.c.active[0], 'entry_skills', None)
    if entry is not None:
        from native_career_sequence_immunity import active
        for lease in (entry.state or {}).get('status', {}).get('career_effect_leases', {}).values():
            if (lease['target'] == r.mall.actor and tuple(lease['scope']) == m.scope()
                    and active(entry, lease, r.clock()) and (lease.get('sequence_owner') or r.clock() < lease['until'])
                    and lease.get('modifiers', {}).get('immune_control')):
                return None
    control = r.document_control
    key = (r.instance, id(m.boss), environment.skill_id, r.flow)
    begin, wire = r._sample()
    pending = control.ground
    if pending is None or pending['key'] != key or pending.get('jiaowang_job') != environment.job_id:
        if job['kind'] == 'front':
            angle = job['front']['facing']
            distance = m.rules['rear_break']['offline']['front_knockback_distance']
        else:
            angle = m.charge['direction']
            distance = m.rules['charge']['offline']['knockback_distance']
        # 六段75厘米检查，避免450厘米端点查询跨过不可通行台阶。
        points = [dict(key=f'jw-player:{m.token}:{m.epoch}:{environment.job_id}:{i}',
            x=round(begin[0]+math.cos(angle)*distance*i/6), y=round(begin[1]+math.sin(angle)*distance*i/6), layer=begin[3]) for i in range(7)]
        ticket = r.terrain.request(r.scene, r.mall.actor, r.context['map_id'], points, wire[2])
        if not ticket:
            raise AwaitGround()
        control.ground = dict(key=key, jiaowang_job=environment.job_id, ticket=ticket,
            begin=begin, wire=wire, points=points, angle=angle, deadline=r.clock()+2, answer=None)
        raise AwaitGround()
    if pending['answer'] is None:
        pending['answer'] = r.terrain.take(pending['ticket'])
    answer = pending['answer']
    if answer is None and r.clock() < pending['deadline']:
        raise AwaitGround()
    if (answer is None or r.clock() > pending['deadline'] or answer.get('scene') != r.scene
            or begin[3] != pending['begin'][3] or math.dist(begin[:3], pending['begin'][:3]) > 60):
        control.ground = None
        raise AwaitGround()
    rows = {v['key']: v for v in answer.get('points', ()) if v.get('ok')}
    path = []
    height = begin[2]
    for point in pending['points']:
        value = rows.get(point['key'])
        if (value is None or (value['x'], value['y'], value.get('layer')) != (point['x'], point['y'], point['layer'])
                or not all(type(value.get(k)) in (int, float) and math.isfinite(value[k]) for k in ('physical_z', 'wire_z'))
                or abs(value['physical_z']-height) > 80):
            break
        height = value['physical_z']
        path.append((point['x'], point['y'], round(value['wire_z']), point['layer']))
    if len(path) > 1:
        path[0] = tuple(round(v) for v in wire)
    else:
        path = []
    return HitControl(control, key, 0, .8, tuple(path), pending['angle'], '蛟王击退')
