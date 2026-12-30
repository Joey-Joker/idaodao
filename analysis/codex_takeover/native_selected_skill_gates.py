"""Selected original Knack Needs* checks on the existing normal skill route.

Pure check only: no cast permission, cost, timers, visual, Store mutation or
PreCast/Logic execution. The caller must have passed its ordinary learned-skill
and socket-owner request validation. A gate-free skill does not need a sample.
"""
import copy


FUNCTIONS = {'NeedsCostExtraFunc': 55, 'NeedsStatusFunc': 62}


def check(skills, spell, flow, target=0):
    profile = getattr(skills, 'profile', None)
    if not profile:
        return None
    row = next((r for r in profile.get('resources', {}).get('rows', ())
                if r.get('id') == spell), None)
    if row is None:
        return None
    gates = []
    for name, field in FUNCTIONS.items():
        for frame in row.get('functions', {}).get(name, {}).get('frames', ()):
            source = frame.get('_knack_source')
            if source:
                if source.get('field') != field:
                    raise ValueError('selected_skill_gate_source_field_mismatch')
                gates.append((name, frame, source))
    if not gates:
        return None
    if spell not in profile.get('skills', ()) or spell not in getattr(skills, 'spells', ()):
        raise ValueError('selected_skill_gate_requires_learned_root')
    e = getattr(skills, 'entry_skills', None)
    if e is None or e.profile is not profile or e.actor != getattr(skills, 'actor', None) or not callable(e.authority):
        raise ValueError('selected_skill_gate_owner_unavailable')
    from native_knack_semantics import selected
    allowed = {d['id'] for d, _ in selected(profile, row)}
    if any(source.get('row_id') not in allowed for _, _, source in gates):
        raise ValueError('selected_skill_gate_not_in_committed_selection')
    context = e.authority('snapshot', dict(spell=spell, flow=flow, target=target, observe_only=True))
    # Evaluation gets detached copies even if an authority test double hands
    # out a live dictionary. Current interpreter must not infer target pools
    # from its source-only resource mapping.
    context = copy.deepcopy(context)
    state = e.fresh_state(context['scope'])
    for name, frame, source in gates:
        for cell in frame.get('conditions', ()):
            args = [a['value'] for a in cell.get('arguments', ())]
            if any(a.get('flag', 0) not in (0, 1) for a in cell.get('arguments', ())):
                raise ValueError('selected_skill_gate_dynamic_operand_unimplemented')
            if cell['operation_name'] == 'MatchRes' and (not args or args[0] != 'EventSource'):
                # The owning private/public snapshot now supplies exact HP
                # from its validated target registry. No Rage/custom pool is
                # invented for an NPC, nor borrowed from the source actor.
                pair = context.get('target_powers', {}).get(0)
                if (len(args) < 2 or args[0] != 'EventTarget' or args[1] != 'Life'
                    or type(pair) not in (tuple, list) or len(pair) != 2
                    or any(type(v) is not int for v in pair)
                    or not 0 <= pair[0] <= pair[1] < 2**31):
                    raise ValueError('selected_skill_gate_target_resource_unavailable')
            if cell['operation_name'] == 'IsInStatus' and args and args[0] != 'EventSource':
                raise ValueError('selected_skill_gate_target_status_unavailable')
        matched = e.condition(frame.get('conditions', ()), state, context)
        if not matched:
            continue
        actions = frame.get('operations', ())
        if any(cell['operation_name'] == 'BlockEvent' for cell in actions):
            raise ValueError('selected_original_' + name + '_blocked')
        unknown = [cell['operation_name'] for cell in actions if cell['operation_name'] not in ('ErrorMsg', 'None')]
        if unknown:
            raise ValueError('selected_skill_gate_operation_unimplemented:' + ','.join(unknown))
    return dict(checked=True, spell=spell, flow=flow, scope=context['scope'],
                gate_frames=len(gates), selected_only=True)
