"""Narrow paid-effect support checks for the installed God runtime adapters."""
import copy

EMPTY_ADD_WARNING='No Add expression; other skill behavior requires separate audit'


def stat_only_row(skill,row):
    """Retain conditional effects in runtime;never turn them into permanent stats.

    Only exactly audited empty Add rows can leave the old unsupported guard.
    All unknown expressions, conditions, warnings and nonempty operations keep
    the existing rejection. This is not a blanket no-op or learn-only waiver.
    """
    if(row.get('unsupported')!=[EMPTY_ADD_WARNING]or row.get('conditions')or row.get('ops')):return row
    from native_shenbing_passives import supports_skill
    from native_shenbing_active import ROOTS,material
    if supports_skill(skill):path='owned-original-conditional-passive-runtime'
    elif skill in ROOTS.values():
        if str(skill)not in material()['rows']:return row
        path='owned-original-peacock-entry-dispatch'
    else:return row
    out=copy.deepcopy(row);out['unsupported']=[];out['_fulfilled_by_runtime']=path
    return out


def validate_decorators(profile,progress,granted):
    """The paid proposed profile must contain the exact current God source."""
    from native_shenbing_entry import owned_ids
    from native_shenbing_advanced import owned_decorators,capability_report
    from native_shenbing_advanced_penetration import load_penetration_policy
    if type(profile)is not dict or '_shenbing_entry'not in profile:raise ValueError('Missing prepared Shenbing runtime profile')
    own=owned_ids(profile)
    if tuple(own)!=tuple(owned_decorators(progress)):raise ValueError('Missing current Shenbing runtime composition')
    if not set(granted)<=set(own):raise ValueError('Granted Shenbing decorators absent from prepared runtime profile')
    report=capability_report(tuple(granted),allow_original_empty=True,penetration_policy=load_penetration_policy())
    if not all(row['supported']for row in report.values()):raise ValueError('Unsupported Shenbing decorator execution path')
    return True


def conditional_skills(skills):
    from native_shenbing_passives import supports_skill
    from native_shenbing_active import ROOTS
    return tuple(s for s in skills if s in ROOTS.values()or supports_skill(s))


def validate_profile(profile,progress,*,granted_decorators,granted_skills):
    validate_decorators(profile,progress,granted_decorators)
    if not set(conditional_skills(granted_skills))<=set(profile.get('skills',())):
        raise ValueError('Conditional Shenbing skill missing from prepared profile')
    from native_shenbing_active import owned_root,entry_resources
    root=owned_root(progress)
    if root is not None and root not in entry_resources(profile)['entries']:
        raise ValueError('Missing current Peacock active dispatch profile')
    return True
