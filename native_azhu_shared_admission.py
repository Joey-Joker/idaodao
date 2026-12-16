"""浪客营第一首领准入，团长保留原阿筑 Actions 和本人 Store。"""
from dataclasses import replace


_PASSIVE_PEER_FIELDS = {
    'scope', 'position', 'hp', 'generation', 'sources', 'published_at',
    'lease_token', 'team_id',
}


def has_sources(snapshot):
    if snapshot is None:
        return False
    return bool(snapshot['sources'] or any(
        value for key, value in snapshot.items() if key not in _PASSIVE_PEER_FIELDS))


def publish(runtime):
    """在原初始化 Store 成功后、首个 EventRead 捕获前公布唯一 NPC owner。"""
    from native_dungeon_azhu import Azhu, resources
    from native_longshou_party import Encounter, LEIZANG, Member, manager
    from native_raid_team import RaidTeam, TeamRejected

    r = runtime
    if not r.active() or type(r.document_mechanics) is not Azhu or not r.document_mechanics.ready:
        return None
    team = r.c.team
    if type(team) is not RaidTeam:
        return None
    current = r.c.shared_npc
    if current is not None and not current.closed:
        if current.encounter.azhu_admission and current.is_owner and not current.closed:
            return current
        raise TeamRejected('本连接已有其他共享首领场次')
    ctx = r.context
    spec = resources()['encounters'][str(ctx['map_id'])]
    if (r.index != 0 or ctx['plane_id'] not in LEIZANG
            or (r.boss['row']['boss_id'], r.boss['row']['template_id'])
            != (spec['boss_id'], spec['template_id']) or r.boss['hp'][0] <= 0):
        raise ValueError('共享阿筑须绑定资料中的本图第一首领')
    service = manager(team)
    with service.registry.lock:
        peer = service.registry._peer(team.lease, owner=True)
        room = service.registry.rooms.get(peer.team_id)
        if room is None or room.team_type != 2 or room.leader != team.actor or len(room.members) < 2:
            return None
        prior = service.encounters.get(room.team_id)
        if prior is not None and not prior.closed:
            raise TeamRejected('当前团队已有其他共享话本场次')
        encounter = Encounter(room.team_id, ctx['id'], team.lease,
            map_id=ctx['map_id'], plane_id=ctx['plane_id'], boss_id=spec['boss_id'],
            template_id=spec['template_id'], created=ctx['created'], azhu_admission=True)
        member = Member(service, encounter, team)
        encounter.members[team.lease.token] = member
        service.encounters[room.team_id] = encounter
        member.committed()
        member.loaded(r)
        # c.shared_npc 持准入/发送租约。团长 r.shared_npc 保持原本地伤害 owner，
        # 防止原共享伤害队列在阿筑 Actions 之外写团长 Store。
        return member


def broadcast(runtime, packets):
    member = runtime.c.shared_npc
    if member is None or not member.encounter.azhu_admission or member.closed:
        return packets
    if member.runtime is not runtime:raise ValueError('共享阿筑反馈不属于本人runtime')
    if not member.is_owner:return packets
    from native_dungeon_azhu import Azhu
    if type(runtime.document_mechanics) is Azhu and not runtime.document_mechanics.ready:
        return packets
    return member.broadcast(packets)


def retire_for_reset(runtime, packets):
    """原重置 Store 成功后撤销旧 NPC，原 leave 沿各本人发送队列交付。"""
    member = runtime.c.shared_npc
    if member is None or not member.encounter.azhu_admission or member.closed:
        return packets
    if not member.is_owner or member.runtime is not runtime:
        raise ValueError('只有原阿筑 NPC owner 可以撤销重置前的实体')
    with member.manager.registry.lock:
        member._own()
        encounter = member.encounter
        if encounter.npc_identity != id(runtime.boss):
            raise ValueError('阿筑重置前共享 NPC 身份已经变化')
        if encounter.azhu_party is not None:encounter.azhu_party.retire()
        encounter.generation += 1
        encounter.npc = None
        encounter.npc_identity = 0
        encounter.threat.clear()
        encounter.threat_receipts.clear()
        encounter.selected = None
        for receiver in encounter.members.values():
            if receiver.closed:
                continue
            receiver.delivered = 0
            receiver.outbox.clear()
            if receiver.ready:
                receiver._queue(packets)
        return list(member.outbox)


def finish_owner(member):
    """第一首领结束后退役本次准入，团长继续原个人后续首领流程。"""
    if not member.encounter.azhu_admission or not member.is_owner or member.closed:
        return
    boss = member.runtime.boss
    if boss is not None and boss['hp'][0] > 0:
        return
    with member.manager.registry.lock:
        if member.combat is not None and member.encounter.combat_active is not None:
            return
        if any(peer.outbox for peer in member.encounter.members.values() if not peer.closed):
            return
        member._retire('azhu_first_boss_finished')
        member.return_pending = False
        # 团长原Runtime发自己的离场包，其他成员沿本人原Travel返回。
        member.outbox.clear()
        member.team.c.shared_npc = None


def observe_combat(registry, peer, snapshot):
    """锁内记录真实有职业来源的发布，阻止来源短暂出现后被空快照掩盖。"""
    service = getattr(registry, '_longshou_party', None)
    if service is None:
        return
    encounter = service.encounters.get(peer.team_id)
    from native_azhu_team_history import record, supported
    if (encounter is not None and encounter.azhu_admission and not encounter.closed
            and has_sources(snapshot)
            and not supported(snapshot)):
        encounter.azhu_sources_revision += 1
    record(registry, peer.team_id)


def team_snapshot(owner, team, value):
    """无职业来源的成员位置/准入变化不会改变团长的历史职业读取。"""
    member = owner.c.shared_npc
    if (member is None or not member.encounter.azhu_admission or member.closed):
        from native_dungeon_azhu import Azhu
        if type(owner.document_mechanics) is Azhu:
            from native_azhu_team_history import event_peer
            identity, binding, peers = value
            # 独立首领保留队伍、角色代次和位置。无受击来源的镜像更新不重开历史窗口。
            live = tuple((p['lease_token'], p['scope'], p['generation'], p['position'], p['hp']) for p in peers)
            sources = tuple(p for p in map(event_peer, peers) if has_sources(p))
            return identity, (*binding, live), sources
        return value
    identity, binding, peers = value
    room = binding[-1]
    from native_azhu_team_history import supported
    meaningful = tuple(peer for peer in peers if has_sources(peer) and not supported(peer))
    if room is not None and not meaningful:
        # 换位时 Registry 已按每个接收者记录当时的同小队来源。当前席位不能替换历史席位。
        room = replace(room, members=(team.lease,), revision=0, arranged=None,
            entered={actor: stamp for actor, stamp in room.entered.items() if actor == team.actor})
    return (identity, (*binding[:-1], room, member.encounter.azhu_sources_revision), meaningful)
