"""Release the captured Baohun second strike on an accepted common roll."""
from native_roll_completion import ROLLS
from native_wudu_mechanics import BAOHUN
from skill_protocol import build_cast_visual_probe
import native_career_sequence as sequence

SECOND = 17101201
ROLL_WINDOW = 1.5


def first_stage_committed(entry, phase, state):
    if phase['root'] != BAOHUN or phase['skill'] != 17101101:
        return
    armed = state.get('career_semantics',{}).get('5',{}).get('statuses',{}).get('baohun_armed')
    if armed and (armed['flow'],armed['generation'])==(phase['flow'],phase['generation']):
        armed['until'] = max(armed['until'],entry.clock()+ROLL_WINDOW)


def prepare(entry, roll, context):
    if (entry.profile['id'] != 5 or not sequence.enabled(entry, BAOHUN)
        or roll['spell'] not in ROLLS or entry.scope != roll['scope']):
        return None
    statuses = roll['state'].get('career_semantics', {}).get('5', {}).get('statuses', {})
    armed = statuses.get('baohun_armed')
    if not armed or entry.clock() >= armed['until'] or armed['generation'] != entry.generation:
        return None
    owner = entry._career_cast_owner
    key = BAOHUN, armed['flow']
    cast = owner.casts.get(key)
    if (not cast or cast.get('charged') is not True or cast.get('entry_controller') != id(entry)
        or cast.get('entry_generation') != entry.generation
        or tuple(cast['entry_scope'][k] for k in ('actor', 'map_id', 'scene', 'instance')) != entry.scope
        or context['private'] and cast['entry_scope']['boss'] != context['target']
        or not any(p['valid'] and (p['root'], p['flow'], p['generation']) == (*key, entry.generation)
                   for p in entry.issued.values())):
        return None
    packet, source = second_phase(entry, cast, key[1], roll['generation'], roll['state'], context)
    wire = source.sequence.plan['stages'][0].get('wire_skill', SECOND)
    # Only the normal successful roll installs this draft. A rejected roll
    # leaves the original paid strike's window available until it expires.
    del statuses['baohun_armed']
    if wire == 17101209:
        # 原17101209的施放者动作持续1秒，翻滚已消费二段机会。
        statuses['baohun_second_armor'] = dict(source=BAOHUN, until=entry.clock()+1.)
    return cast, packet, source


def second_phase(entry, cast, flow, generation, state, context, *, hit_position=None):
    direction = cast['request']['caster_direction']
    stage = sequence._stage(entry, BAOHUN, SECOND, delay=0)
    if hit_position is not None:
        stage['row']['_baohun_hit_position'] = tuple(hit_position)
    plan = dict(spell=BAOHUN, flow=flow, direction=direction, scope=entry.scope,
                generation=generation, mode='variant', stages=[stage],
                state=state, packets=[], precast_unresolved=[])
    prepared = sequence.adapted_plan(sequence.prepare(entry, plan, None, context))
    sequence.validate(entry, prepared, context)
    wire = prepared['stages'][0].get('wire_skill', SECOND)
    packet = build_cast_visual_probe(wire, entry.actor, flow, routine=0x101, caster_direction=direction)
    return packet, sequence.phase_annotation(prepared, 1)


def issue(entry, followup, *, incoming=False):
    if followup is None:
        return []
    cast, packet, source = followup
    plan = source.sequence.plan
    # The original paid cast supplies its target lock, flow and phase receipt.
    # Adopt it into the already committed roll generation after the old
    # issued tokens have been revoked. No second entry fee or cooldown runs.
    sequence._record_receipt(entry, source.sequence)
    cast['entry_generation'] = entry.generation
    entry.issued[packet] = dict(kind='default', skill=SECOND, root=BAOHUN, flow=plan['flow'],
        generation=entry.generation, binding=cast['entry_scope'], valid=True, ordinal=1,
        expires=entry.clock()+5, last=True, career_sequence=source, common_motion_operations=[],
        baohun_roll=not incoming)
    entry.emit('wudu_baohun_incoming_followup_issued' if incoming else 'wudu_baohun_roll_followup_issued', flow=plan['flow'], skill=SECOND)
    return [packet]


def keep_roll_after_kill(owner, entry, phase):
    pending = entry.pending
    if not phase.get('baohun_roll') or not pending:
        return False
    roll = pending['plan']
    if roll['spell'] not in ROLLS or roll['generation'] != phase['generation']:
        return False
    cast = owner.casts[(roll['spell'], roll['flow'])]
    # The paired self movement still has to complete after its own strike
    # removes the target that was present when the roll paid its cost.
    cast['entry_scope']['boss'] = None
    pending['binding']['boss'] = None
    return True
