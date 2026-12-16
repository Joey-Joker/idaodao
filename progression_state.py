"""Align saved HP/MP with the selected original career/level, without bag resets."""
import copy

def scaled_powers(powers,profile):
    expected={i:profile['powers'][i] for i in (0,1)}
    if any(type(v) is not int or v<1 for v in expected.values()):raise ValueError('invalid progression maxima')
    result={}
    for index,maximum in expected.items():
        current,previous_max=powers[index]
        scaled=(current*maximum+previous_max//2)//previous_max
        if current:scaled=max(1,scaled)
        result[index]=(min(maximum,scaled),maximum)
    from native_power4 import append_aligned
    return append_aligned(result,powers,profile)

def clamped_powers(powers,profile):
    """Temporary maximum changes preserve actual HP/MP; increasing max is no heal."""
    expected={i:profile['powers'][i] for i in (0,1)}
    if any(type(v)is not int or v<1 for v in expected.values()):raise ValueError('invalid progression maxima')
    result={i:(min(maximum,powers[i][0]),maximum) for i,maximum in expected.items()}
    from native_power4 import append_aligned
    return append_aligned(result,powers,profile)

def align_powers(mall,profile,emit):
    expected={i:profile['powers'][i] for i in (0,1)}
    if any(type(v) is not int or v<1 for v in expected.values()):raise ValueError('invalid progression maxima')
    old=mall.store.state.powers
    proposed=copy.deepcopy(mall.store.state)
    # A saved music maximum may have expired while disconnected. Re-login
    # cannot refill health by rescaling its old percentage.
    has_music=bool(mall.store.state.identity.get('activities',{}).get('music_local_gain',{}).get('completed'))
    travel=proposed.travel
    manor=any(context and 'manor_match' in context for context in
              (travel['instance'], (travel['pending'] or {}).get('previous_instance')))
    from native_dungeon_yaoyue import saved_inner_layers
    mingyu=any(saved_inner_layers(context) for context in
               (travel['instance'], (travel['pending'] or {}).get('previous_instance')))
    from title_item_catalog import resources as title_resources
    titles=title_resources()
    primary_titles={key for key,entry in titles['titles'].items()
                    if str(entry['definition']['nSpell_id'])in titles['primary_skills']}
    has_primary_titles=bool(primary_titles.intersection(proposed.achievements.get('titles',{})))
    proposed.powers=(clamped_powers if has_music or manor or mingyu or has_primary_titles or profile.get('_story_tutorial_buffs') and proposed.story_opening else scaled_powers)(old,profile)
    if proposed.powers==old:return False
    mall.store._commit(proposed);mall._restore()
    emit('progression_powers_aligned',actor=mall.actor,level=profile['level'],before=old,after=proposed.powers)
    return True
