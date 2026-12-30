"""A committed public cast may outlive its selected hostile.

The original selection remains its scope identity and last observed aim.
It never becomes a living target or authorizes a new spawn. Area selection
still considers only current living members of that cast's generation map.
"""
from native_career_target_registry import point


def retired(owner,e,cast,actor,mob):
    if(e.profile.get('_description_semantics_enabled')is not True or not cast
       or not cast.get('charged')or cast.get('entry_controller')!=id(e)
       or cast.get('entry_generation')!=e.generation or cast.get('entry_scope',{}).get('boss')!=actor):return None
    aim=cast.get('locked_target_pose')
    if aim is None:return None
    if mob is not None:
        if mob.get('actor')!=actor or mob.get('generation')!=cast.get('generation'):
            raise ValueError('Original selected hostile generation replaced')
        if mob.get('alive')is not False or mob.get('hp',(1,))[0]!=0:return None
        aim=mob['physical_position']
    return point(aim)
