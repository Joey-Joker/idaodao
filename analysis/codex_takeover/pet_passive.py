"""Project passive skill effects from the character's enabled pets."""

from functools import cache

from identity_hunting_pet_catalog import skills


@cache
def _max_effects(skill_type):
    return {sid: int(row['iEffectParam1']) for sid, row in skills().items()
            if row['eSkillType'] == skill_type and row['eEffectRule'] == 'PSER_MAX'}


def max_effect(state, skill_type):
    pets = state.identity['activities'].get('pets', {}).get('owned', {})
    enabled = [pet for pet in pets.values() if pet['status_mask'] & 1]
    if not enabled:
        return 0
    effects = _max_effects(skill_type)
    return max((effects.get(skill['skill_id'], 0) for pet in enabled
                for skill in pet['common_skills']), default=0)
