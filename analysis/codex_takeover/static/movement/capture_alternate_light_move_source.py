"""Read only the original alternate-light-move definitions in an owned session."""

from hashlib import sha256
import json
from pathlib import Path
import sys
from types import FunctionType

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import read_shenbing_combat_resources as owner
from static.shenbing.passive_resource_reader import _private

SKILLS = [1101800, 1200001]
BUFFS = [11009, 11012, 11013]
PREFIX = ROOT / 'static/feature_resources/runtime_20261029_082307/skills.json'
BUFF_SOURCE = ROOT / 'static/combat/shared_buff_resources.json'


def reference(path):
    return dict(path=path.relative_to(ROOT).as_posix(), sha256=sha256(path.read_bytes()).hexdigest())


def run(session):
    owner.validate_session(session)
    skills = {row['id'] for row in json.loads(PREFIX.read_bytes())['rows']}
    buffs = {row['id'] for row in json.loads(BUFF_SOURCE.read_bytes())['membership_index']}
    if not set(SKILLS) <= skills or not set(BUFFS) <= buffs:
        raise ValueError('Original captured Qinggong definitions missing')
    skill_source = reference(PREFIX)
    buff_source = reference(BUFF_SOURCE)
    skill_reader = _private('owned_light_move_skills', ROOT / 'static/shenbing/active_resource_reader.py')
    buff_reader = _private('owned_light_move_buffs', ROOT / 'static/combat/entry_buff_condition_reader.py')
    skill_reader.load_request = lambda: dict(skill_ids=SKILLS, optional_skill_ids=[], source=skill_source)
    buff_reader.load_request = lambda: dict(exact_buff_ids=BUFFS, buff_group_references=[], source=buff_source)
    buff_reader.REQUEST_SHA = buff_source['sha256']

    def stamps():
        sources = [reference(p) for p in (PREFIX, BUFF_SOURCE, Path(__file__),
                   ROOT / 'static/combat/entry_buff_condition_reader.py')]
        return {**owner.hashes(), **{r['path']: r['sha256'] for r in sources}}

    scope = dict(owner.run.__globals__)
    scope.update(MAX_BYTES=2*1024*1024, MAX_SECONDS=12, hashes=stamps,
                 load_request=lambda: None,
                 read_active_resources=lambda rd,base,**kw:
                     skill_reader.read_active_resources(rd,base,max_seconds=5.),
                 read_advanced_decos=lambda rd,base,**kw:
                     buff_reader.read_entry_buffs(rd,base,max_seconds=5.),
                 read_skill_cd_bindings=lambda *args: {})
    result = FunctionType(owner.run.__code__,scope,'capture_light_move_static_data')(session)
    result['schema'] = 'owned-movement-alternate-roots-static-resource-capture-v1'
    return result


if __name__ == '__main__':
    session, = sys.argv[1:]
    owner.validate_session(session)
    target = Path(__file__).with_name(session + '_alternate_light_move_source_v2.json')
    if target.exists():
        raise FileExistsError('Original movement capture already exists')
    try:
        result = run(session)
    except (OSError, ValueError) as error:
        with target.with_suffix('.error.json').open('x', encoding='utf-8') as stream:
            json.dump(dict(session=session,error=str(error)),stream,ensure_ascii=False)
        raise
    with target.open('x',encoding='utf-8') as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2)
