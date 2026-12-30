"""Conglong Wuchen attackability from the owner's published mechanic state."""

CAREER=10


def until(profile,state,scope):
    if profile.get('_description_semantics_enabled')is not True or profile['id']!=CAREER:
        return 0
    own=state.get('career_semantics',{}).get(str(CAREER))
    if own is None or own.get('scope')!=list(scope):return 0
    status=own.get('statuses',{}).get('wuchen')
    return 0 if status is None else status['until']


def active(profile,state,at,scope):
    return at<until(profile,state,scope)


def active_entry(entry,scope,at):
    if entry.profile.get('_description_semantics_enabled')is not True or entry.profile['id']!=CAREER:
        return False
    return active(entry.profile,entry.fresh_state(scope),at,scope)
