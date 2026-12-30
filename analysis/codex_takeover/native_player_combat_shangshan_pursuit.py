"""上善已付款追打的地形、来源和受方快照绑定。"""
from native_player_combat_skills import SHANGSHAN

MOTION = 'player_shangshan_pursuit_motion'
GEOMETRY = 'shangshan_pursuit_ground'
CONTROL_SLOT = 'shangshan_pursuit'


def prepare(service, raw, phase, motion):
    from native_career_motion_bridge import install, validate_store_draft
    from native_career_phase_sources import shangshan_pursuit_landed
    from native_player_combat_targets import PlayerTarget
    from native_zhenwu_target_visuals import phase_packets

    e = service.entry
    if MOTION not in phase:
        if not shangshan_pursuit_landed(motion) or type(motion.proposal.job.target) is not PlayerTarget:
            raise ValueError('真人追打需要到达原地形趋近点的已签发阶段')
        validate_store_draft(motion, service.host.store.state)
        install(motion, committed_store=service.host.store.state)
        phase[MOTION] = motion
    bound = phase[MOTION]
    if bound.raw != raw:
        raise ValueError('真人追打原阶段包改变')
    packet, = phase_packets(e, phase, [bound.visual], motion=bound)
    return packet


def phase_facts(entry, phase, target):
    from native_career_motion_bridge import Prepared
    from native_career_motion_owner import _SEAL, _payload
    from native_career_phase_sources import shangshan_pursuit_landed

    motion = phase.get(MOTION)
    if type(motion) is not Prepared or motion.phase is not phase or motion.bridge.e is not entry:
        raise ValueError('真人追打缺少本阶段已准备的地形回执')
    p = motion.proposal
    attacker = p.job.target
    if (p.seal is not _SEAL or p.payload_sha256 != _payload(p) or not shangshan_pursuit_landed(motion)
        or p.token not in motion.bridge.service.installed or attacker.actor != target):
        raise ValueError('真人追打地形回执或原攻击者改变')
    return dict(endpoint=p.physical_path[-1], target_position=attacker.physical, target_generation=attacker.generation)


def request_facts(relation, facts):
    request = relation.service._reservation(relation).request
    s = relation.target_snapshot
    source = relation.source_snapshot
    if (request.payload['source']['facts'] != facts or facts['root'] != SHANGSHAN
        or facts['phase'] != SHANGSHAN or facts['ordinal'] != 1 or facts['last_phase'] is not True
        or facts['scope'] != tuple(source.context['scope']) or facts['generation'] != source.generation
        or facts['flow'] != relation.flow or facts['target'] != relation.target.actor
        or request.key != f'player:{SHANGSHAN}:{relation.flow}:{source.generation}:1'):
        raise ValueError('真人追打必须来自已付款的原Request')
    geometry = facts[GEOMETRY]
    if (geometry['target_generation'] != s.entry_id
        or tuple(geometry['target_position']) != tuple(s.context['position'])):
        from native_player_combat_transfer import TransferRejected
        raise TransferRejected('真人追打原攻击者已离开确认的趋近点')
    return facts


def origin(relation):
    request = relation.service._reservation(relation).request
    return tuple(request_facts(relation, request.payload['source']['facts'])[GEOMETRY]['endpoint'])
