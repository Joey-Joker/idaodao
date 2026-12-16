"""话本硬性失败，准备个人草稿后沿原writer安装死亡与实体清理。"""
import copy
import time
from native_dungeon_packets import build_unit_powers, build_unit_dead


def prepare(runtime, mechanic, receipt, reason, *, holder_drop=False, stage=None):
    """由该角色owner线程调用；共享截止保留返回值供同凭据重试。"""
    r = runtime
    before = r.store.state
    draft = copy.deepcopy(before)
    draft.powers[0] = (0, draft.powers[0][1])
    draft.travel['instance']['casts'] = (draft.travel['instance']['casts'] + [receipt])[-256:]
    from native_dungeon_jiaowang import Jiaowang
    if type(mechanic) is Jiaowang:
        mechanic._retire(draft, mechanic.nodes)
    drops, drop_packets = mechanic.prepare_drops(draft) if holder_drop else ((), ())
    if stage is not None:
        stage(draft)
    entry = getattr(r.c.active[0], 'entry_skills', None)
    from native_career_sister_incoming import prepare_owner_death
    sister = prepare_owner_death(r, entry, draft, state=entry.state if entry else None,
                                 event_id=receipt)
    if sister is not None:
        draft = sister.after_store_state
        sister.service.validate(sister)
    from native_changsheng_fusion_puppet import prepare_owner_death as prepare_puppet
    puppet = prepare_puppet(r, entry, draft, None)
    if puppet is not None:
        draft = puppet.after_store_state
        puppet.service.validate(puppet, draft)
    return dict(runtime=r, mechanic=mechanic, before=before, draft=draft,
                draft_before=copy.deepcopy(draft), receipt=receipt, reason=reason,
                holder_drop=holder_drop, drops=drops, drop_packets=drop_packets,
                sister=sister, puppet=puppet, completed=False, committed_fault=False)


def commit(proposal, *, at=None):
    r = proposal['runtime']
    mechanic = proposal['mechanic']
    draft = proposal['draft']
    sister, puppet = proposal['sister'], proposal['puppet']
    if proposal['committed_fault']:
        raise RuntimeError('话本硬失败Store已提交后安装失败，禁止重放')
    if proposal['completed']:
        return []
    if r.store.state is not proposal['before'] or draft != proposal['draft_before']:
        raise ValueError('话本硬失败保留草稿或原Store已变化')
    if sister is not None:
        sister.service.validate(sister)
    if puppet is not None:
        puppet.service.validate(puppet, draft)

    def installed():
        if sister is not None:
            sister.service.install_after_store(sister, committed_store=r.store.state, action=None)
        if puppet is not None:
            puppet.service.install(puppet)
        if proposal['holder_drop']:
            mechanic.install_drops(proposal['drops'])

    try:
        r._commit(draft, after_store=installed)
        mechanic.failed = not proposal['holder_drop']
        r.effect.powers[0] = draft.powers[0]
        r.dead_at = (r.clock() if at is None else at) + 5
        packets = [build_unit_powers(r.mall.actor, hp=draft.powers[0]), *r._clear_casts()]
        from native_dungeon_jiaowang import Jiaowang
        if type(mechanic) is Jiaowang:
            packets.extend(mechanic.cleanup())
        if sister is not None:
            packets.extend(sister.packets)
        if puppet is not None:
            packets.extend(puppet.packets)
        packets.extend(proposal['drop_packets'])
        packets.append(build_unit_dead(r.mall.actor, timestamp=int(time.time())))
        r.emit('dungeon_mechanic_failed', instance=r.instance, receipt=proposal['receipt'],
               reason=proposal['reason'], retry_seconds=5)
        notice = ('：持有双剑掉回原剑位，5秒后复起，保留本轮首领和六剑进度。'
                  if proposal['holder_drop'] else '：本轮挑战失败，5秒后在本图复起并重置首领。')
        if draft.travel['instance'].get('xingliujian', {}).get('assassin_retry'):
            notice = '，5秒后在本图复起。'
        packets.extend(r._notice(proposal['reason'] + notice))
    except Exception:
        if r.store.state is not proposal['before']:
            proposal['committed_fault'] = True
        raise
    proposal['completed'] = True
    return packets


def fail(mechanic, reason, *, holder_drop=False):
    r = mechanic.r
    if r.document_mechanics is not mechanic or not mechanic.active():
        raise ValueError('话本失败来源已变化')
    receipt = f'document-failure:{mechanic.token}:{mechanic.round}'
    if receipt in r.context['casts']:
        return []
    return commit(prepare(r, mechanic, receipt, reason, holder_drop=holder_drop))
