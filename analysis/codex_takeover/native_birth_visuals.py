"""Pure original-resource Boss birth visual plans; no state/buff/damage logic.

The child order and wait guards are an explicit offline presentation policy.
The original server's child selection, conditions and phase timing are unknown.
Raw original animation event delays/durations remain inside the client 15F
behavior. Runtime only schedules steps, with actor/instance ownership guards.
"""
from functools import lru_cache
from pathlib import Path
import copy,json,math
from skill_protocol import build_cast_visual_probe
from skill_cast_routines import START,CHANT,PREPARE,DEFAULT,INTERRUPT,FINISH

HERE=Path(__file__).resolve().parent
PATH=HERE/'static/dungeons/intro/birth_visual_plans.json'
POLICY='offline-original-born-visual-sequence-v1'
USAGE_TO_ROUTINE={0x20:START,2:CHANT,4:PREPARE,1:DEFAULT,0x10:INTERRUPT,8:FINISH}

@lru_cache(maxsize=1)
def catalog():
    return json.loads(PATH.read_text(encoding='utf-8'))

def plan(skill_id):
    """Return metadata for all16 captured roots; unsupported visual has steps[]."""
    try:return copy.deepcopy(catalog()['plans'][str(int(skill_id))])
    except (KeyError,ValueError,TypeError):raise ValueError('uncaptured original birth root') from None

def build_step(actor_id,root_skill_id,step_index,*,request_flow=0,direction=None):
    """Original15F visual only; no targets/events, MP, CD or server Logic.

    Caller must first prove this root belongs to the spawned template's original
    BornEvent, and cancel pending steps on skip/death/leave/map/actor changes.
    Nonzero child Logic is deliberately NOT invoked by this presentation path.
    """
    if type(actor_id)is not int or not 0<actor_id<2**64:raise ValueError('actor RID')
    if type(step_index)is not int or step_index<0:raise ValueError('step index')
    p=plan(root_skill_id)
    try:step=p['steps'][step_index]
    except IndexError:raise ValueError('missing original visual step') from None
    return build_cast_visual_probe(step['skill_id'],actor_id,request_flow,
                                  routine=step['routine'],caster_direction=direction)

def describe_behavior(row):
    """Attacker-only phases and conservative OFFLINE guard, not exact clip length.

    Only Animation(type0) has verified timing-base layout used here. Raw m_fTime
    is retained as a guard candidate; it is not asserted to be a start offset.
    Many type49 records have a different layout; never read their+10 as time.
    """
    usage=0;timings=[];raw_times=[];events=0
    for element in row['elements']:
        enabled=False
        for group in element['groups']:
            if group['name']!='attacker':continue
            for strike in group['strikes']:
                raw=float(strike['time'])
                if not math.isfinite(raw) or raw<0:raise ValueError('invalid original strike time')
                raw_times.append(raw)
                for case in strike['compact_cases']:
                    for event in case['events']:
                        if not event['enabled']:continue
                        enabled=True;events+=1
                        if event['type']!=0:continue
                        delay,duration=float(event['left_time']),float(event['time'])
                        if not all(math.isfinite(x) and x>=0 for x in (delay,duration)):
                            raise ValueError('invalid original animation time')
                        timings.append(dict(delay=delay,duration=duration,end=delay+duration))
        if enabled:usage|=element['usage']
    if not usage:return None
    if usage&~sum(USAGE_TO_ROUTINE):raise ValueError('unresolved behavior phase')
    routine=sum(mask for flag,mask in USAGE_TO_ROUTINE.items() if usage&flag)
    # Add START only as a transaction identity marker; empty START resource is
    # harmless. Actual phase flags come from the original attacker elements.
    routine|=START
    source_bound=max([.25,*raw_times,*[t['end'] for t in timings]])
    guard=min(15.,source_bound+.15)
    return dict(routine=routine,usage_mask=usage,animation_timings=timings,
                raw_strike_times=raw_times,enabled_attacker_events=events,
                max_duration=guard,guard_policy='min(15,max(.25,raw_m_fTime,animation_end)+.15);offline-not-exact-clip-duration')
