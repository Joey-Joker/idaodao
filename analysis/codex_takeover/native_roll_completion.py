"""Committed Common rolls do not inherit the generic entry-family800ms hold.

This tests transaction completion, not physical animation completion. Original
cost, cooldown, phase authority and flow dedup stay in their existing owners.
No FINISH, movement, cost, damage, clock or persistence writer lives here.
"""
ROLLS=frozenset((1107001,1107002,1107003,1107004,1107005,1107006,1107007,1107008))

def completed_single_roll(e,r):
    return completed_common_phase(e,r,ROLLS)


def completed_common_phase(e,r,roots):
    pending=e.pending
    if not pending or not pending.get('valid'):return False
    plan=pending.get('plan',{});root=plan.get('spell');stages=plan.get('stages',())
    if root not in roots or len(stages)!=1 or pending.get('index')!=1 or pending.get('mode')!='open':return False
    if plan.get('scope')!=e.scope:return False
    stage=stages[0]
    skill=stage.get('skill')
    if stage.get('delay')!=0 or (root in ROLLS and skill!=root):return False
    phase=e.authorize(stage.get('default'))
    if not phase or phase.get('kind')!='default' or phase.get('last')is not True or phase.get('done')is not True:return False
    if (phase.get('root'),phase.get('skill'),phase.get('flow'),phase.get('generation'),phase.get('ordinal'))!=(root,skill,plan.get('flow'),plan.get('generation'),1):return False
    key=(phase['generation'],root,phase['flow'],1)
    if key in getattr(r,'_entry_motion_jobs',{}):return False
    cast=r.casts.get((root,phase['flow']),{})
    private=bool(plan.get('scope',(0,0,0,0))[3])
    return bool((not private or cast.get('accepted'))and cast.get('charged')and cast.get('hit')
        and cast.get('entry_controller')==id(e)and cast.get('entry_generation')==phase['generation'])
