"""描述回归的源码边界；根目录角色持久化数据不属于验证输入。"""
from pathlib import PurePosixPath

ROOT_JSON_INPUTS=frozenset((
 'create_role_candidate.manifest.json','items_candidate.manifest.json',
 'scene_candidate.manifest.json','offline_dungeon_rules.json',
 'offline_identity_rules.json','offline_world_mob_rules.json',
 'dungeon_debug_authorizations.json','dungeon_feique_cast_authorizations.json',
 'dungeon_preview_authorizations.json','skill_autotest_authorizations.json',
))


def source_file(name):
 path=PurePosixPath(str(name).replace(chr(92),'/').casefold())
 return len(path.parts)>1 or path.suffix!='.json' or path.name in ROOT_JSON_INPUTS
