"""Project passive skill effects from the character's enabled pets."""

from functools import cache

from identity_hunting_pet_catalog import skills


@cache
def _max_effects(skill_type):
    return {sid: int(row['iEffectParam1']) for sid, row in skills().items()
            if row['eSkillType'] == skill_type and row['eEffectRule'] == 'PSER_MAX'}


def active_pets(state):
    """Pets providing passive skills: explicitly enabled ones, or all owned pets when none is enabled."""
    pets = list(state.identity['activities'].get('pets', {}).get('owned', {}).values())
    enabled = [pet for pet in pets if pet['status_mask'] & 1]
    return enabled or pets


def max_effect(state, skill_type):
    pets = active_pets(state)
    if not pets:
        return 0
    effects = _max_effects(skill_type)
    return max((effects.get(skill['skill_id'], 0) for pet in pets
                for skill in pet['common_skills']), default=0)
