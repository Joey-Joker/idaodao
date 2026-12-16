"""Read-only deferred module/resource closure for the unified release freezer."""
from pathlib import Path
import hashlib,json

ROOT=Path(__file__).resolve().parent
MODULES=('native_shenbing_entry','native_shenbing_advanced','native_shenbing_advanced_qls',
    'native_shenbing_combat','native_shenbing_combat_runtime','native_shenbing_advanced_penetration',
    'native_shenbing_passives','native_shenbing_passive_entry','native_shenbing_passive_damage',
    'native_shenbing_active','native_shenbing_active_motion','native_shenbing_active_dispatch','native_shenbing_ground','native_shenbing_ground_damage',
    'native_shenbing_dabei','native_shenbing_hit','native_shenbing_ordinary','native_shenbing_penetration_runtime',
    'native_shenbing_runtime_support','native_combat_effect_pipeline','native_shenbing_release')


def closure_paths():
    """No game/session/save access; verify all retained evidence references."""
    import importlib
    for name in MODULES:importlib.import_module(name)
    from native_shenbing_active import material as active
    from native_shenbing_ground import ground_ranks,NPC_SOURCE,DAMAGE_SOURCE,CD_SOURCE
    from native_shenbing_passives import resources as passive
    from native_shenbing_advanced import resources as advanced
    active_data=active();passive_data=passive();advanced();ground_ranks()
    paths={name+'.py'for name in MODULES}
    paths.update((NPC_SOURCE,DAMAGE_SOURCE,CD_SOURCE))
    from native_shenbing_dabei import material as dabei,SKILL_SOURCE,BUFF_SOURCE
    dabei();paths.update((SKILL_SOURCE,BUFF_SOURCE))
    paths.update('static/shenbing/'+name for name in ('active_catalog.json','active_motion_policy.json',
        'advanced_effect_catalog.json','advanced_effect_policy.json','passive_catalog.json'))
    references=[active_data['source'],*passive_data['sources']]
    data=json.loads((ROOT/'static/shenbing/advanced_effect_catalog.json').read_bytes())
    references.extend((data['source'],dict(path=data['source']['prefix_crosscheck_path'],sha256=data['source']['prefix_crosscheck_sha256'])))
    for reference in references:
        path=(ROOT/reference['path']).resolve()
        if not path.is_relative_to(ROOT/'static')or hashlib.sha256(path.read_bytes()).hexdigest()!=reference['sha256']:
            raise ValueError('Changed or foreign Shenbing retained source')
        paths.add(path.relative_to(ROOT).as_posix())
    return tuple(sorted(paths))
