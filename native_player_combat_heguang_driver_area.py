"""44904 驱影：按同段接触确定倍率，先提交 NPC，再按真人提交回执返阳。"""
import math

from native_player_combat_skills import DRIVER, HEGUANG

AREA = 'heguang_player_area'
COMPLETE = 'heguang_player_area_complete'
SUMMARY = 'heguang_player_area_summary'
POLICY = 'LOCAL 44904 shadow original18108105 forward rectangle 2200x600x4000cm intersected with original3000cm scalar maximum; committed distinct-player hit ACK grants Yang once per stage; damage +10% per additional player hit normally or target hit when empowered'


def contains(geometry, position):
    origin, direction, _ = geometry
    from native_player_combat_heguang import POJUN_SHADOW_RANGE_CM,POJUN_SHADOW_MAX_CM,POJUN_SHADOW_HEIGHT_CM,POJUN_AREA_WIDTH_CM
    dx,dy,dz=(position[n]-origin[n] for n in range(3))
    forward=dx*math.cos(direction)+dy*math.sin(direction)
    lateral=-dx*math.sin(direction)+dy*math.cos(direction)
    tolerance=.001
    return (position[3]==origin[3] and -tolerance<=forward<=POJUN_SHADOW_RANGE_CM+tolerance
            and abs(lateral)<=POJUN_AREA_WIDTH_CM/2+tolerance and abs(dz)<=POJUN_SHADOW_HEIGHT_CM
            and math.hypot(dx,dy,dz)<=POJUN_SHADOW_MAX_CM+tolerance)


def forward_geometry(active):
    origin = tuple(active['shadow_position'])
    center = tuple(active['center'])
    window = active['window']
    direction = (math.atan2(center[1]-origin[1], center[0]-origin[0])
                 if window.target and not window.implicit_target and center[:2] != origin[:2]
                 else active['direction'])
    return origin, direction, center


def stage_packets(entry, job, geometry, actors):
    from native_puppet_protocol import build_puppet_turn
    from native_zhenwu_shadow import shadow_actor_id
    from native_zhenwu_target_visuals import aim_packet
    from skill_protocol import build_cast_visual_probe

    _, direction, _ = geometry
    # 18108105 是共斗者的原剑气行；不授予 18108005 要求的 181538。
    raw = build_cast_visual_probe(18108105, entry.actor, job['wire_flow'], routine=0x101, caster_direction=direction)
    return build_puppet_turn(shadow_actor_id(entry.actor), direction), aim_packet(raw, direction, actors, cooperator=True)


def _finish(entry, active, job):
    area = job[AREA]
    if area.get(COMPLETE):
        return
    area['done'] = True
    job[SUMMARY] = (tuple(actor for actor, _ in area['committed']), area['damage'])
    job[COMPLETE] = True
    from native_career_driver_parent import _finish_stage, _service
    _finish_stage(_service(entry), active, job, entry.clock())


def begin(service, active, job, peers, rng):
    from native_player_combat_driver import ACK_SECONDS
    job[AREA] = dict(geometry=active['heguang_pojun_geometry'], remaining=peers, contacts={},
                     applying=False, player_count=1, target_count=1, damage_count=1, rng=rng,
                     committed=(), damage=0,
                     deadline=service.entry.clock()+2*ACK_SECONDS*max(1, len(peers)))


def _submit_next(service, active, job):
    from native_player_combat_driver import accept
    from native_player_combat_relation import Rejected
    from native_player_combat_transfer import TransferRejected
    from native_raid_team import TeamRejected

    if service.tx.blocked:
        return True
    area = job[AREA]
    while area['remaining'] and service.entry.clock() < area['deadline']:
        peer = area['remaining'][0]
        try:
            accept(service, active, job, peer=peer)
        except (Rejected, TransferRejected, TeamRejected) as error:
            # 申请可能已回放该目标的接触RNG；未签发时保留已提交的阶段进度。
            service.host.rng.setstate(area['rng_after_npc'] if area['applying'] else area['rng'])
            if str(error) in ('目标正在结算自己的已付款主击', '先处理本owner已收到的玩家命中'):
                return True
            service.host.emit('career_driver_player_rejected', reason=str(error), policy=POLICY)
            area['remaining'] = area['remaining'][1:]
        else:
            return True
    return False


def collect(service, active, job):
    if _submit_next(service, active, job):
        return None
    area = job[AREA]
    if service.entry.clock() >= area['deadline']:
        area['contacts'].clear()
        area['remaining'] = ()
    return tuple(peer for peer, _ in area['contacts'].values())


def apply(service, active, job, peers, target_count, damage_count, rng_after_npc):
    job[AREA].update(applying=True, remaining=peers, player_count=len(peers),
                     target_count=target_count, damage_count=damage_count,
                     rng_after_npc=rng_after_npc)
    return resume(service, active, job)


def resume(service, active, job):
    if not _submit_next(service, active, job):
        _finish(service.entry, active, job)
    return []


def settle_contact(service, source, request, ack):
    from native_player_combat_driver import validate
    from native_player_combat_transfer import Prepared

    service.tx.validate_ack(request, ack)
    area = source.job[AREA]
    peer = area['remaining'][0]
    if (area['applying'] or source.job['player_request'] != request.token
            or peer.lease.actor != request.target.actor):
        raise ValueError('和光破军接触回执必须属于当前原影子段')

    def install():
        if ack.accepted:
            area['rng'] = ack.value['after_rng']
            service.host.rng.setstate(area['rng'])
            if ack.value['hit']:
                area['contacts'][peer.lease.actor] = peer, request.token
        area['remaining'] = area['remaining'][1:]
        source.job.pop('player_request')
        source.phase['done'] = True
        service.sources.pop(request.key)
        service.raw.pop(request.key)
        service.manager.relations.grants.pop(request.payload['relation'], None)

    return Prepared(None, lambda: validate(source, stage='settle'), install, {}, (), {})


def grant_yang(builder, source, plan):
    area = source.job.get(AREA)
    if area is None or not plan['hits'][0]['hit']:
        return
    actors = {actor for actor, _ in area['committed']} | {source.facts['target']}
    if len(actors) < 2:
        return
    from native_career_mechanic_state import NAMESPACE
    receipt = f'once:heguang_multiplayer_yang:{DRIVER}:{source.generation}:{source.facts["flow"]}:{source.facts["ordinal"]}'
    own = builder.state[NAMESPACE]['0']
    if receipt not in own['once']:
        current, maximum = builder.powers[10]
        builder.powers[10] = (min(maximum, current+1), maximum)
        own['once'] = (own['once']+[receipt])[-512:]


def install(source, ack):
    job = source.job
    area = job[AREA]
    job.pop('player_request')
    area['remaining'] = area['remaining'][1:]
    if ack.accepted:
        area['damage'] += ack.value['plan']['damage']
        if ack.value['hit']:
            area['committed'] = (*area['committed'], (source.facts['target'], ack.value['quotation']['request']))
    if not area['remaining']:
        _finish(source.entry, source.active, job)
