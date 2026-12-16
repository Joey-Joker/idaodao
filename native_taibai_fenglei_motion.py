"""风雷原目标突进：四点查地形，单Dash只编码起终两点。"""
from functools import lru_cache
from dataclasses import replace
import copy
import hashlib
import json
import math

from native_taibai_mechanics import FENGLEI

FEATURE = 'fenglei.pass_through'
POLICY = ('原161070 DT_DASH0/CMRPT_TARGET_MOVED1/-150cm；'
          'LOCAL按长说明沿施法者至当前目标方向穿过150cm；地形四点校验，客户端到达待验')


@lru_cache(maxsize=1)
def source():
    from native_career_described_motion import SOURCE, SOURCE_SHA
    raw = SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_SHA:
        raise ValueError('风雷原位移采集来源改变')
    row, = [r for r in json.loads(raw)['rows'] if r['skill'] == FENGLEI]
    event, = row['events']
    expected = dict(group='attacker', usage=1, strikeType=0, caseType=0, type=6, enabled=1,
                    dashType=0, target=1, distance=-150, distanceMax=0, refPosType=1,
                    rotateAngle=0, verticalApproach=0, verticalToTarget=0, ignoreBlock=0)
    if row['behavior'] != 161070 or row['direction'] != 0 or any(event[k] != v for k, v in expected.items()):
        raise ValueError('风雷原目标突进字段改变')
    return event['distance']


def spec(authority, action):
    from native_career_described_motion import _cast
    e = authority.controller
    if (e.profile['id'] != 1 or e.profile.get('_description_semantics_enabled') is not True
            or authority.root != FENGLEI or authority.skill != FENGLEI
            or authority.behavior != 161070 or authority.ordinal != 1):
        raise ValueError('穿目标位移须绑定风雷原阶段')
    cast = _cast(authority)
    expected = dict(kind='movement', mode='through_target', feature=FEATURE,
                    target=cast.original_context['target'], source_root=FENGLEI)
    if action != expected or cast.batch.actions.count(expected) != 1:
        raise ValueError('穿目标位移须来自风雷本次已付款动作')
    return dict(signed_distance_cm=source(), policy=POLICY)


def refresh_motion(motion, job):
    """已付款风雷只在原期限内重取同一真人或已提交NPC路径的位置。"""
    from native_player_combat_targets import PlayerTarget
    from native_career_target_registry import Target, bind, selected
    from native_career_motion_owner import _authority, _job_hash, _geometry, _sample, _only_receipts_changed, QUERY_SECONDS, MAX_DRIFT, MAX_STEP
    from native_career_motion_maintenance import matches
    from fashion_youyu_effects import _check
    if job.authority.root != FENGLEI:
        return job
    if type(job.target) is Target and job.target.registry.private:
        job = motion.refresh(job)
        context = dict(job.authority.original_context,scope=job.authority.scope)
        registry = bind(motion.owner,motion.controller,dict(scope=job.authority.scope))
        current = selected(registry,job.target.actor)
        if current.physical == job.target.physical and current.wire == job.target.wire:
            return job
        if job.state != job.before_state or job.store_base != job.before_store:
            raise ValueError('风雷NPC行走只能接续原未提交地形任务')
        begin,points,direction,target,anchor,policy = _geometry(job.authority,job.action,job.extra,context,registry)
        ticket = job.terrain.request(job.authority.scope[2],job.authority.scope[0],job.authority.scope[1],list(points),begin['position'][2])
        if not ticket:
            raise ValueError('风雷NPC行走的新地形查询未受理')
        updated = motion._replace_job(job,replace(job,target=target,points=points,direction=direction,ticket=ticket,
            deadline=min(job.commit_deadline,motion.owner.clock()+QUERY_SECONDS),signature=''))
        motion.answers.pop(job.ticket,None)
        return updated
    if type(job.target) is not PlayerTarget:
        return job
    if _job_hash(job) != job.signature:
        raise ValueError('风雷原地形任务已改变')
    _authority(job.authority)
    service = motion.owner.c.player_combat
    old = job.target.relation
    old.service.validate(old, service.lease, check_snapshots=False)
    try:
        _check(old.source_snapshot)
        _check(old.target_snapshot)
        return job
    except ValueError as error:
        if str(error) != 'Youyu owner snapshot retired':
            raise
    e = motion.controller
    pose = _sample(motion.owner,job.authority.scope)
    if (pose['position'][3] != job.begin['position'][3]
            or math.dist(pose['physical_position'][:2],job.begin['physical_position'][:2]) > MAX_DRIFT
            or abs(pose['physical_position'][2]-job.begin['physical_position'][2]) > MAX_STEP):
        raise ValueError('风雷等待地形期间施法者起点已改变')
    powers = motion._actual_powers()
    if (motion.owner.clock() >= job.commit_deadline or motion.owner.terrain is not job.terrain
            or job.state != job.before_state or job.store_base != job.before_store
            or e.state != job.before_state or e.scope != job.before_scope
            or not matches(motion.owner.store,job.before_store,motion.owner.store.state,
                           job.before_powers,powers,_only_receipts_changed)):
        raise ValueError('风雷等待地形期间施放来源已改变或过期')
    service.c.fashion_youyu.publish_current()
    relation = old.service.authorize(service.lease,job.target.actor,root=FENGLEI,flow=old.flow)
    previous = service.relations.get(job.target.actor)
    try:
        snapshot = relation.target_snapshot
        if (relation.duel != old.duel or relation.battlefield != old.battlefield
                or relation.target is not old.target or relation.source is not old.source
                or snapshot.entry_id != job.target.generation
                or snapshot.context['scope'] != old.target_snapshot.context['scope']
                or snapshot.profile != old.target_snapshot.profile
                or tuple(snapshot.context['powers'][0]) != job.target.before['hp']
                or tuple(snapshot.context['powers'][3]) != job.target.before['dingli']):
            raise ValueError('风雷目标连接、场景、属性或资源已改变')
        service.relations[job.target.actor] = relation
        context = service.context(FENGLEI,old.flow,job.target.actor)
        begin,points,direction,target,anchor,policy = _geometry(job.authority,job.action,job.extra,context,None)
        changed = points != job.points or target.physical != job.target.physical or target.wire != job.target.wire
        ticket = job.ticket
        if changed:
            ticket = job.terrain.request(job.authority.scope[2],job.authority.scope[0],job.authority.scope[1],list(points),begin['position'][2])
            if not ticket:
                raise ValueError('风雷移动目标的新地形查询未受理')
        updated = replace(job,target=target,points=points,direction=direction,
                          before_store=copy.deepcopy(motion.owner.store.state),store_base=copy.deepcopy(motion.owner.store.state),
                          before_powers=powers,ticket=ticket,
                          deadline=min(job.commit_deadline,motion.owner.clock()+QUERY_SECONDS)if changed else job.deadline,
                          signature='')
        updated = motion._replace_job(job,updated)
    except (ValueError,OSError):
        if previous is None:service.relations.pop(job.target.actor,None)
        else:service.relations[job.target.actor] = previous
        old.service.grants.pop(relation.token,None)
        raise
    job.authority.phase['player_motion_relation'] = relation.token
    old.service.grants.pop(old.token,None)
    if changed:motion.answers.pop(job.ticket,None)
    return updated
