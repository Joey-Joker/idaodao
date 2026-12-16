"""Socket-owner bridge for the source-bound Bianfu shield transactions.

No thread, file write or native input. The normal entry authority owns the
single durable Store commit; a quote is installed only after that succeeds.
Knockdown/knockup selection and wire remain explicitly unresolved.
"""
import copy
import hashlib
import math
import pickle
from dataclasses import dataclass, replace
from weakref import WeakValueDictionary

from native_wudu_bianfu import ENTRY, CANCEL, BianfuShield, entry_resources
from native_skill_cooldowns import binding, build_skill_cooldown

SOURCE_BEFORE_SHA256 = 'ca30fc697f6f21d854927d644dd24b171415f3d30da6c6624156159fbe7a235c'
_POLL_SEAL = object()
_POLLS = WeakValueDictionary()
_INSTALLED_POLLS = WeakValueDictionary()


def attach(controller):
    if not hasattr(controller, 'bianfu_controller'):
        controller.bianfu_controller = None
    if controller.profile.get('id') != 5 or ENTRY not in controller.profile.get('skills', ()):
        return
    if controller.bianfu_controller is None:
        controller.bianfu_controller = BianfuShield(controller.actor, controller.clock)
    for row in entry_resources(controller.profile):
        # The captured entry prefix proves null Logic/PreCast pointers only.
        # Do not relabel omitted original prerequisites as a recovered null.
        row['functions']={name:dict(null=False,frames=[],offline_omitted_unknown=True)
                          for name in ('CostExtraFunc','NeedsCostExtraFunc','NeedsStatusFunc',
                                       'SelectPositionFunc','OnLearnFunc','PreCastFunc',
                                       'LogicFunc','ShowInDynamicFunc')}
        for name,key in (('LogicFunc','logicFunction'),('PreCastFunc','preCastFunction')):
            if row.get(key)=='0x0':row['functions'][name]=dict(null=True,frames=[])
        controller.rows[row['id']] = row
    controller.data['entries'][ENTRY] = dict(career=5, name='蝙蝠掠夜', mode='support', xp=False,
                                            bianfu_owned=True)


def handles(controller, spell):
    return bool(controller and spell == ENTRY and controller.profile.get('id') == 5
                and ENTRY in controller.profile.get('skills', ())
                and getattr(controller, 'bianfu_controller', None) is not None)


def allows_recast(controller, scope, spell):
    return bool(handles(controller, spell) and controller.bianfu_controller.can_cancel(scope))


def owns_cancel_phase(controller, context, row):
    """Prove the hidden row from the committed cast and issued DEFAULT."""
    if (context.get('root') != ENTRY or row.get('id') != CANCEL
        or context.get('phase') != CANCEL or not handles(controller, ENTRY)):
        return False
    scope, flow, generation = (context.get(k) for k in ('scope', 'flow', 'generation'))
    if (scope != controller.scope or generation != controller.generation
        or row != controller.row(CANCEL)):
        return False
    key = (scope, 'cast', flow)
    if key not in getattr(controller, '_bianfu_local_applied', {}):
        return False
    # Only the committed cancel plan can issue this skill under ENTRY. The
    # scheduler may have cleared its pending cursor before a phase retry.
    return any(phase.get('kind') == 'default' and phase.get('root') == ENTRY
        and phase.get('skill') == CANCEL and phase.get('flow') == flow
        and phase.get('ordinal') == 1 and not phase.get('done')
        and controller.authorize(raw) is phase for raw, phase in controller.issued.items())


def _cooldown_packet(shield, state, *, at=None):
    b = binding(ENTRY)
    if not b:
        raise ValueError('Original Bianfu cooldown binding unavailable')
    now = shield.clock() if at is None else at
    if state.instance and now < state.until:
        return build_skill_cooldown(b, total_ms=0, remaining_ms=0)
    remaining = min(state.cooldown_ms, max(0, math.ceil((state.cooldown_until-now)*1000)))
    return build_skill_cooldown(b, total_ms=state.cooldown_ms, remaining_ms=remaining)


def prepare(controller, spell, flow, direction, context):
    if not handles(controller, spell):
        return None
    shield = controller.bianfu_controller
    expected = copy.deepcopy(context['powers'])
    if shield.can_cancel(context['scope']):
        quote = shield.quote_cancel(context['scope'], flow, expected)
        child = CANCEL
    else:
        # Unknown native control state is never fabricated to obtain the
        # Qisha five-second reduction. An explicit owner boolean is required.
        controlled = context.get('source_controlled')
        quote = shield.quote_open(context['scope'], flow, controller.profile, expected,
                                  controlled=True if controlled is None else bool(controlled))
        child = ENTRY
    row = controller.row(child)
    state = controller.fresh_state(context['scope']); state['version'] += 1
    return dict(spell=spell, flow=flow, direction=direction, scope=context['scope'], state=state,
                costs=quote.power_changes(), expected_powers=expected,
                packets=[*quote.packets, _cooldown_packet(shield, quote.after)],
                stages=[dict(skill=child, row=row, hold=.8, delay=0, behavior=row['behaviorID'])],
                mode='support', generation=controller.generation+1,
                policy='original-description-bianfu-owned-entry-v1',
                bianfu_transition=quote, ack_spell=child)


def charge_metadata(controller, proposal, mp, cd):
    quote = proposal.get('bianfu_transition')
    if quote is None:
        return mp, cd, False
    if not handles(controller, proposal['spell']) or quote.kind not in ('open', 'cancel'):
        raise ValueError('Invalid Bianfu entry proposal')
    controller.bianfu_controller.validate(quote, proposal['expected_powers'])
    if quote.after.scope and quote.after.scope != proposal['scope']:
        raise ValueError('Foreign Bianfu scope')
    if quote.kind == 'cancel' and not controller.bianfu_controller.can_cancel(proposal['scope']):
        raise ValueError('Bianfu cancel window expired')
    return mp, quote.after.cooldown_ms if quote.kind == 'open' else 0, quote.kind == 'cancel'


def validate_before_store(controller, proposal, current_powers):
    quote = proposal.get('bianfu_transition')
    if quote is not None:
        controller.bianfu_controller.validate(quote, current_powers)


def committed(controller, proposal, before_powers):
    quote = proposal.get('bianfu_transition')
    if quote is None:
        return
    controller.bianfu_controller.commit(quote, before_powers)
    controller.emit('bianfu_shield_committed', actor=controller.actor, transition=quote.kind,
                    until=quote.after.until, control_pending=quote.control,
                    unresolved=list(quote.unresolved), policy=proposal['policy'])


def _prepare_action_poll(controller, action, *, speed_expiry_only):
    """Use the original explicit-time shield quotes and detached bridge builder."""
    import native_bianfu_local_bridge as bridge
    from native_bianfu_effects import POLICY, cleanup_effects
    from native_career_action_defense import at
    owner = controller._bianfu_local_owner
    if owner is not action.owner or action.entry is not controller:
        raise ValueError('蝙蝠 poll 与原动作 owner 不符')
    now = at(action, controller.bianfu_controller, action.scope)
    dead = owner.store.state.powers[0][0] <= 0
    if dead:
        context = action.context(dict(powers=copy.deepcopy(action.before.powers)))
        registry = None
    else:
        context, registry = bridge._bound_poll_context(controller, owner)
        context = action.context(context)
    shield = controller.bianfu_controller
    if not speed_expiry_only:
        transition = (shield._quote_clear_at('dead', state=shield.state, at=now) if dead
                      else shield._quote_expire_at(state=shield.state, at=now))
        if transition is not None:
            return bridge.prepare(controller, transition, context, registry=registry, action_read=action)
    state = controller.state
    marker = (state or {}).get('status', {}).get('bianfu_native_speed')
    if dead and not speed_expiry_only:
        owned = tuple((buff, row['serial']) for buff, row in
                      (state or {}).get('buffs', {}).get(str(controller.actor), {}).items()
                      if bridge._owned(row, controller.actor, action.scope))
        if not owned and marker is None:
            return None
        bundle = cleanup_effects(action.scope, now, 'dead')
        key = (action.scope, 'cleanup', 'dead', owned)
    elif marker is not None and now >= marker['until']:
        bundle = dict(policy=POLICY, scope=list(action.scope), at=now, native_buffs=[],
                      remove_native_buffs=[], speed=[], remove_speed=[], threat=[], controls=[])
        key = (action.scope, 'speed_expired', marker['buff'], marker['serial'], marker['until'])
    elif speed_expiry_only:
        return None
    else:
        from native_dungeon_healing import received
        transition = shield._quote_periodic_at(action.scope, context['powers'],
            expected_hp=context['powers'][0], received_heal=lambda amount: received(owner, amount),
            state=shield.state, at=now)
        return (None if transition is None else
                bridge.prepare(controller, transition, context, registry=registry, action_read=action))
    return bridge._prepare(controller, None, context, registry, state, bundle, key, event_time=now)


@dataclass(frozen=True, eq=False)
class Poll:
    seal: object
    controller: object
    owner: object
    action: object
    at: float
    local_fx: object
    speed: object
    before_store: object
    store: object
    after_state: dict
    packets: tuple
    shield_before: tuple
    local_receipts: tuple
    speed_receipts: tuple
    payload_sha256: str


def _poll_payload(p):
    from native_career_action_owner import _bianfu_fingerprint
    from native_career_speed_owner import Speed, _payload
    speed = ((id(p.speed), id(p.speed.seal), id(p.speed.token), id(p.speed.owner),
              id(p.speed.controller), p.speed.payload_sha256, _payload(p.speed)) if type(p.speed) is Speed
             else p.speed)
    registry = p.local_fx.registry
    registry_identity = (None if registry is None else
        (id(registry), id(registry.seal), id(registry.controller), registry.scope,
         registry.kind, registry.service_ids))
    return hashlib.sha256(pickle.dumps((id(p.controller), id(p.owner), id(p.action), p.at,
        id(p.local_fx.seal), registry_identity, _bianfu_fingerprint(p.local_fx),
        speed, id(p.before_store), vars(p.before_store),
        id(p.store), vars(p.store), p.after_state, p.packets, p.shield_before,
        p.local_receipts, tuple((id(key), value) for key, value in p.speed_receipts)), protocol=5)).hexdigest()


def prepare_poll(controller, *, speed_expiry_only=False, action_read=None):
    import native_bianfu_local_bridge as bridge
    import native_career_speed_owner as speed_owner
    from native_career_speed_runtime import prepare as prepare_speed, prepare_revoke, Unavailable
    from native_item_effects import build_power_sync
    if action_read is None:
        local_fx = (bridge.prepare_bound_speed_expiry(controller) if speed_expiry_only
                    else bridge.prepare_bound_poll(controller))
    else:
        local_fx = _prepare_action_poll(controller, action_read, speed_expiry_only=speed_expiry_only)
    if local_fx is None:
        return None
    owner = controller._bianfu_local_owner
    now = controller.clock() if action_read is None else action_read.at
    proposed = copy.deepcopy(owner.store.state)
    changes = local_fx.power_changes()
    packets = list(local_fx.all_packets)
    if changes:
        packets.append(build_power_sync(controller.actor, changes))
    transition = local_fx.transition
    if transition is not None and transition.before.instance and not transition.after.instance:
        packets.append(_cooldown_packet(controller.bianfu_controller, transition.after, at=now))
    for index, pair in changes.items():
        if index in (0, 1, 4):
            proposed.powers[index] = pair
    if local_fx.before_powers[0][0] <= 0:
        state, restored, diagnostics = prepare_revoke(controller, local_fx.state_after, scope=local_fx.scope)
        if diagnostics:
            raise ValueError('; '.join(diagnostics))
        local_fx = replace(local_fx, state_after=state)
        packets.extend(restored)
        speed = None
    else:
        context, _ = bridge._bound_poll_context(controller, owner)
        context['powers'] = copy.deepcopy(local_fx.before_powers)
        if action_read is not None:
            context = action_read.context(context)
        speed = prepare_speed(owner, controller, local_fx.state_after, context, proposed)
        if action_read is not None and type(speed) is Unavailable:
            raise ValueError(speed.reason)
    after_state = copy.deepcopy(local_fx.state_after)
    if type(speed) is speed_owner.Speed:
        after_state = speed_owner.merge_state(speed, after_state)
        packets.extend(speed.packets)
    shield = controller.bianfu_controller
    proposal = Poll(_POLL_SEAL, controller, owner, action_read, now, local_fx, speed,
        owner.store.state, proposed, after_state, tuple(packets),
        (shield.state, shield._serial, tuple(shield._seen.items())),
        tuple(getattr(controller, '_bianfu_local_applied', {}).items()),
        tuple(getattr(controller, '_career_speed_receipts', {}).items()), '')
    object.__setattr__(proposal, 'payload_sha256', _poll_payload(proposal))
    _POLLS[id(proposal)] = proposal
    validate_poll(proposal)
    return proposal


def validate_poll(p, *, installed=False):
    import native_bianfu_local_bridge as bridge
    import native_career_speed_owner as speed_owner
    from native_career_speed_runtime import validate as validate_speed
    if (type(p) is not Poll or p.seal is not _POLL_SEAL or _POLLS.get(id(p)) is not p
            or p.payload_sha256 != _poll_payload(p)):
        raise ValueError('蝙蝠原 poll 封存提案已变化')
    e, owner, fx = p.controller, p.owner, p.local_fx
    if e._bianfu_local_owner is not owner or owner.c.active[0].entry_skills is not e:
        raise ValueError('蝙蝠原 poll owner 已变化')
    if not installed:
        if _INSTALLED_POLLS.get(id(p)) is p or owner.store.state is not p.before_store:
            raise ValueError('蝙蝠原 poll 已提交或 Store 已变化')
        if p.action is not None:
            p.action.validate()
            p.action.before.validate()
            if p.action.at != p.at or p.action.entry is not e or p.action.owner is not owner:
                raise ValueError('蝙蝠原 poll 动作边界已变化')
        powers = dict(e.effect.powers)
        powers.update(owner.store.state.powers)
        bridge.validate(fx, powers)
        validate_speed(p.speed)
        return p
    if owner.store.state is not p.store or e.state != p.after_state:
        raise ValueError('蝙蝠原 Store 或 Entry 安装不完整')
    if (e.scope != fx.scope or e.generation != fx.generation_before
            or e.serial != max(fx.serial_before, fx.serial_after)):
        raise ValueError('蝙蝠原 Entry 代际已变化')
    local_receipts = (*p.local_receipts, (fx.key, True))[-256:]
    if tuple(e._bianfu_local_applied.items()) != local_receipts:
        raise ValueError('蝙蝠原 bridge 安装凭据不符')
    state, serial, seen = p.shield_before
    if fx.transition is not None:
        state = fx.transition.after
        serial = max(serial, state.instance)
        seen = (*seen, (fx.transition.key, True))[-256:]
    shield = e.bianfu_controller
    if (shield.state, shield._serial, tuple(shield._seen.items())) != (state, serial, seen):
        raise ValueError('蝙蝠原护盾安装凭据不符')
    speed_receipts = p.speed_receipts
    if type(p.speed) is speed_owner.Speed:
        speed_receipts = (*speed_receipts, (p.speed.token, True))[-256:]
    if tuple(getattr(e, '_career_speed_receipts', {}).items()) != speed_receipts:
        raise ValueError('蝙蝠原速度安装凭据不符')
    powers = dict(fx.before_powers)
    powers.update(p.store.powers)
    powers.update(fx.changes)
    if e.effect.powers != powers or e.effect.ready_at != p.store.ready_at:
        raise ValueError('蝙蝠原资源安装不完整')
    for row in fx.targets:
        if row.node != row.after:
            raise ValueError('蝙蝠原目标安装不完整')
    return p


def commit_poll(p):
    """One original Store write, followed by the original shield/bridge/speed installs."""
    import native_bianfu_local_bridge as bridge
    from native_career_speed_runtime import installed as install_speed
    validate_poll(p)
    p.owner.store._commit(p.store)
    if p.owner.store.state is not p.store or p.payload_sha256 != _poll_payload(p):
        raise ValueError('蝙蝠原 Store 尚未提交封存草稿')
    changes = bridge.committed(p.local_fx, p.local_fx.before_powers, commit_shield=True)
    p.owner.mall._restore()
    p.controller.effect.powers.update(changes)
    install_speed(p.owner, p.controller, p.speed, ())
    validate_poll(p, installed=True)
    _INSTALLED_POLLS[id(p)] = p
    return list(p.packets)


def poll(controller,*,speed_expiry_only=False):
    if getattr(controller,'_bianfu_local_owner',None)is not None:
        try:
            proposal = prepare_poll(controller, speed_expiry_only=speed_expiry_only)
            return [] if proposal is None else commit_poll(proposal)
        except (ValueError,OSError)as error:
            controller.emit('bianfu_local_poll_deferred',actor=controller.actor,reason=str(error))
            return []
    shield = getattr(controller, 'bianfu_controller', None)
    if shield is None:
        return []
    if controller.effect is not None and controller.effect.powers.get(0, (1, 1))[0] <= 0:
        quote = shield.quote_clear('dead')
    else:
        quote = shield.quote_expire()
    if quote is None:
        return []
    packets = [*quote.packets, _cooldown_packet(shield, quote.after)]
    shield.commit(quote, {})
    return packets


def clear(controller, reason='scene_changed'):
    # Lifecycle revocation changes only transient effects, never HP/resources.
    # Clear auxiliary effects even when the shield was cancelled earlier.
    packets=[]
    if controller.scope is not None and controller.profile.get('id')==5:
        import native_bianfu_local_bridge as bridge
        context=dict(scope=controller.scope,powers=copy.deepcopy(controller.effect.powers)if controller.effect else {})
        cleanup=bridge.prepare_cleanup(controller,context,reason)
        if cleanup is not None:
            bridge.validate(cleanup,context['powers'],shield=False)
            bridge.committed(cleanup,context['powers'])
            packets.extend(cleanup.packets)
    controller._bianfu_local_owner=None
    shield = getattr(controller, 'bianfu_controller', None)
    quote = shield.quote_clear(reason) if shield else None
    if quote is None:
        return packets
    packets.extend([*quote.packets, _cooldown_packet(shield, quote.after)])
    shield.commit(quote, {})
    return packets
