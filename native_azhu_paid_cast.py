"""已付款归真首片沿原报价输入重新计算，源 RNG 仍由本人线程安装。"""
import copy
from npc_terrain import show_committed_damage


def can_requote(payload):
    inputs = payload.get('cast_quotes', ())
    return bool(inputs) and len(inputs) == len(payload['quotes'])


def requote(service, job):
    from native_azhu_shared_damage import validate_source, seal_source
    from native_career_action_owner import _profile_stamp
    from native_career_effects import modify_combatant
    from native_dungeon_damage import npc_from_node
    from native_dungeon_units import position
    from native_shenbing_hit import quote_player
    from native_career_action_owner import POLICY
    from native_career_state_patch import make, apply
    from native_career_target_registry import bind
    from native_wanxiang_guard_counter import fifth_controls
    import native_career_effects as effects

    member = service.member
    r = member.runtime
    e = r.c.active[0].entry_skills
    with member.manager.registry.lock:
        member._own()
        validate_source(service, job)
        payload = job['payload']
        if (member.encounter.combat_active is not job or job['source'] != member.lease.token
                or job['status'] != 'granted' or not can_requote(payload)):
            raise ValueError('已付款首片重报价须回到原源方预约线程')
        if r.rng.getstate() != payload['paid_rng_after']:
            raise ValueError('已付款首片原 RNG 已被后续动作改变')
        quoted = {row['receipt']: row for row in payload['cast_quotes']}
        rng = copy.deepcopy(r.rng)
        node = copy.deepcopy(job['npc'])
        physical, _ = position(node, job['npc_at'])
        next_quotes = []
        for original in payload['quotes']:
            source = quoted[original['receipt']]
            if (_profile_stamp(e.profile) != source['profile']
                    or (original['target'], original['generation']) !=
                    (node['actor'], job['generation'])):
                raise ValueError('已付款首片源面板或原目标代际已变化')
            # 每式复用最初一次报价的抽样起点，失败和重新报价均不抽 live RNG。
            rng.setstate(source['rng_before'])
            clone = copy.copy(e)
            clone._career_mirror_source = e
            clone.state = copy.deepcopy(source['source_state'])
            clone.clock = lambda: source['at']
            target = modify_combatant(clone,
                npc_from_node(node, position=physical, now=job['npc_at']))
            context = dict(source['context'], target=node['actor'],
                           target_powers={0: tuple(node['hp'])})
            quote_owner = copy.copy(r)
            quote_owner.rng = rng
            quote_owner.clock = lambda: job['npc_at']
            numeric = quote_player(quote_owner, source['root'], source['caster'], target,
                root=source['root'], resolved_spell=source['leaf'], context=context,
                policy=POLICY, rng=rng, aggregate_combo=False, now=job['npc_at'],
                career_modifiers=source['modifiers'])
            plan = dict(original['damage_plan'], **numeric)
            quote = copy.deepcopy(original)
            quote.update(damage_plan=plan, expected_position=physical,
                death_token=f"{e.scope[2]}:{node['actor']}:{job['generation']}"
                if plan['killed'] else None)
            next_quotes.append(quote)
            node.update(hp=tuple(plan['new_hp']), dingli=tuple(plan['new_dingli']), aggro=True)
        refreshed = copy.deepcopy(payload)
        refreshed['quotes'] = tuple(next_quotes)
        refreshed['requote_rng_after'] = rng.getstate()
        context = dict(payload['cast_quotes'][0]['context'])
        from native_career_action_read import active
        action = active(e)
        if action is not None:
            context = action.context(context)
        registry = bind(r, e, context)
        extra = effects.prepare(e, fifth_controls(e, next_quotes),
            payload['cast_control_base'], context, registry=registry, cooldowns=r.cooldowns)
        if extra.deferred or extra.after_serial != e.serial:
            raise ValueError('原归真重报价控制不能追加 allocator 或未执行动作')
        effects.validate(extra, cooldowns=r.cooldowns)
        node.update(next((patch.changes for patch in extra.targets
                          if patch.target.actor == node['actor']), {}))
        refreshed['patch_bases'] = ((node['actor'], copy.deepcopy(job['npc'])),)
        refreshed['patches'] = ((node['actor'], node),)
        refreshed['target_feedback'] = tuple(extra.packets)
        refreshed['cast_source_before'] = copy.deepcopy(e.state)
        refreshed['cast_source_identity'] = id(e.state)
        refreshed['cast_source_serial'] = e.serial
        refreshed['cast_source_after'] = apply(e.state,
            make(payload['cast_control_original'], extra.state))
        job['payload'] = refreshed
        job['status'] = 'prepared'
        seal_source(service, job)
        r.emit('azhu_paid_cast_requoted', receipt=job['event'],
               source_at=job['azhu_source'].at, target_at=job['npc_at'],
               target_hp=job['npc']['hp'])


def validate_source(service, job):
    payload = job['payload']
    if 'requote_rng_after' not in payload:
        return
    r = service.member.runtime
    e = r.c.active[0].entry_skills
    if (id(e.state) != payload['cast_source_identity']
            or e.state != payload['cast_source_before'] or e.serial != payload['cast_source_serial']
            or r.rng.getstate() != payload['paid_rng_after']):
        raise ValueError('已付款首片待安装的原来源状态已变化')


def finish(service, job):
    from native_azhu_shared_damage import validate_source

    member = service.member
    r = member.runtime
    with member.manager.registry.lock:
        member._own(live=False)
        validate_source(service, job)
        if (member.encounter.combat_active is not job or job['status'] != 'committed'
                or job['source'] != member.lease.token
                or r.rng.getstate() != job['payload']['paid_rng_after']):
            raise ValueError('已付款首片源 RNG 安装须保留原成功目标回执')
        e = r.c.active[0].entry_skills
        from native_career_target_registry import bind
        registry = bind(r, e, dict(scope=e.scope))
        after = copy.deepcopy(job['payload']['cast_source_after'])
        try:
            r.rng.setstate(job['payload']['requote_rng_after'])
            e.state = after
            for actor, _ in job['payload']['patches']:
                for name in ('_career_control_registries', '_career_effect_target_registries'):
                    refs = getattr(e, name, None)
                    if refs is None:
                        refs = {}
                        setattr(e, name, refs)
                    refs[actor] = registry
            show_committed_damage(r.terrain, e.scope,
                (quote['damage_plan'] for quote in job['payload']['quotes']))
        except Exception as error:
            job['status'] = 'source_fault'
            job['error'] = str(error)
            raise RuntimeError('已付款首片目标已提交后来源安装失败，禁止重放') from error
        job['status'] = 'settled'
        member.encounter.combat_active = None
        member.encounter.combat_history[(job['source'], job['event'])] = 'settled'
        r.emit('azhu_paid_cast_source_installed', receipt=job['event'])
