"""Isolated candidate predicate; not imported by production.

This proves transaction completion only, not physical animation completion.
No new FINISH, path, cost, cooldown, damage or permission is introduced.
"""
ROLLS=frozenset((1107002,1107005,1107006,1107007,1107008))

def completed_single_roll(e,r):
    pending=e.pending
    if not pending or not pending.get('valid'):return False
    plan=pending.get('plan',{});root=plan.get('spell');stages=plan.get('stages',())
    if root not in ROLLS or len(stages)!=1 or pending.get('index')!=1 or pending.get('mode')!='open':return False
    stage=stages[0]
    if stage.get('skill')!=root or stage.get('delay')!=0:return False
    raw=stage.get('default');phase=e.authorize(raw)
    if not phase or phase.get('kind')!='default' or phase.get('last')is not True or phase.get('done')is not True:return False
    if (phase.get('root'),phase.get('skill'),phase.get('flow'),phase.get('generation'),phase.get('ordinal'))!=(root,root,plan.get('flow'),plan.get('generation'),1):return False
    key=(phase['generation'],root,phase['flow'],1)
    if key in getattr(r,'_entry_motion_jobs',{}):return False
    cast=r.casts.get((root,phase['flow']),{})
    private=bool(plan.get('scope',(0,0,0,0))[3])
    return bool((not private or cast.get('accepted'))and cast.get('charged')and cast.get('hit')and cast.get('entry_controller')==id(e)
        and cast.get('entry_generation')==phase['generation'])

def bind_candidate(e,r):
    """Exercise existing production writer with just the candidate hold exemption.

    Adjusts the synthetic case's old deadline only around commit. The new
    cast still goes through original learned, resource, CD, scope and Store CAS.
    """
    original=e.authority
    def candidate(action,proposal):
        if action!='commit'or not completed_single_roll(e,r):return original(action,proposal)
        old=e.pending;deadline=old['next_at'];old['next_at']=min(deadline,r.clock())
        try:return original(action,proposal)
        finally:old['next_at']=deadline
    e.bind_authority(candidate)
