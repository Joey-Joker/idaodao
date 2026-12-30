"""User-selected offline player recovery; original level cap is unchanged.

The missing original continuous speed is not claimed recovered. On2026-11-01
the user chose one percent of that original cap per minute (about100 minutes).
Changing configuration never grants a new full balance or retroactive ticks.
"""
from vitality_state import validate,advance,UINT32_MAX
POLICY='user-offline-one-percent-cap-per-minute-v1'

def player_schedule(state, base):
    from pet_passive import max_effect
    bonus=max_effect(state,'PST_VITALITY_EXTRA_RESOTRE')
    if not bonus:return base
    maximum=state.identity['vitality']['maximum']
    return (*base,(43200,maximum*bonus//100))

def configure(state,now,schedule):
    out=validate(state)
    if type(now)is not int or now<out['last_update']:raise ValueError('Vitality recovery clock rollback')
    period=60 if out['maximum']else 0
    count=out['maximum']//100
    if out['maximum']%100:raise ValueError('Original vitality maximum must support exact one-percent ticks')
    if (out['restore_sec'],out['restore_count'])==(period,count):return out
    out=advance(out,now,schedule)
    out.update(restore_sec=period,restore_count=count,last_update=now,
        next_restore=now+period if period and out['current']<out['maximum']else UINT32_MAX)
    return validate(out)

def metadata():return dict(id=POLICY,period_seconds=60,fraction_numerator=1,fraction_denominator=100)
