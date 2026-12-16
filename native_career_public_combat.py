"""Explicit offline combat lease on Entry's existing scene state.

Committed damage dealt or received refreshes the actor's local ten-second
combat interval in the current public scene.
"""
import math
NS='career_public_combat'
SECONDS=10
POLICY='LOCAL public combat ten seconds after actual positive committed impact'


def initial(scope):return dict(schema=1,scope=tuple(scope),until=0.,policy=POLICY)


def value(e,scope,now):
    state=e.state if e.scope==scope and e.state is not None else e.fresh_state(scope)
    row=state.get('status',{}).get(NS)
    if row is None:return None
    if (row.get('schema')!=1 or tuple(row.get('scope',()))!=tuple(scope)
        or row.get('policy')!=POLICY or type(row.get('until'))not in(int,float)
        or not math.isfinite(row['until'])or row['until']<0):raise ValueError('Owned public combat lease corrupted')
    return now<row['until']


def renewed(previous,scope,at,**origin):
    row=previous if previous is not None else initial(scope)
    if tuple(row.get('scope',()))!=scope or row.get('policy')!=POLICY:raise ValueError('Foreign public combat lease')
    until=at+SECONDS
    if until<row['until']:return row
    return dict(initial(scope),until=until,**origin)


def impact(state,context,primary):
    if context['private']or primary is None or primary['damage']<=0:return
    if type(context.get('target_generation'))is not int:raise ValueError('Actual public impact lifetime required')
    status=state.setdefault('status',{})
    status[NS]=renewed(status.get(NS),tuple(context['scope']),context['now'],source_root=context['root'],
        flow=context['flow'],generation=context['generation'],ordinal=context['ordinal'],
        target=context['target'],target_generation=context['target_generation'])
