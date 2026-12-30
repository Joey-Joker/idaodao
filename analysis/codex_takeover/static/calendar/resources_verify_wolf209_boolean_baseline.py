"""用改前布尔谓词的内存目录对照已有集成失败，不回滚共享文件。"""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent / 'world_mobs')]
import static.world_mobs.native_world_mob_catalog as catalog_module
from static.world_mobs.test_world_mob_session import WorldSessionTests


def main():
    path = Path(catalog_module.__file__)
    source = path.read_text('utf-8')
    current_predicate = "if a.get('bFighting','').upper() not in ('TRUE','1'):"
    assert source.count(current_predicate) == 1
    previous = source.replace(current_predicate, "if a.get('bFighting','').upper()!='TRUE':")
    namespace = dict(__file__=str(path), __name__='calendar_legacy_mob_build')
    exec(compile(previous, str(path), 'exec'), namespace)
    namespace['atomic_json'] = lambda *args: None
    with contextlib.redirect_stdout(io.StringIO()):
        legacy = namespace['build']()
    current = json.loads(catalog_module.PATH.read_text('utf-8'))
    same = all(legacy['maps']['10011'][key] == current['maps']['10011'][key]
               for key in ('points', 'definitions'))
    assert same
    suite = unittest.TestSuite(WorldSessionTests(name) for name in (
        'test_public_map_spawn_after_service_camp_init_and_real_skill_damage',
        'test_role_reentry_and_private_map_cannot_reuse_old_wild_targets'))
    stream = io.StringIO()
    with patch.object(catalog_module.WorldMobCatalog, 'map',
                      lambda self, mid: copy.deepcopy(legacy['maps'].get(str(mid)))):
        result = unittest.TextTestRunner(stream=stream, verbosity=1).run(suite)
    report = dict(scope='Legacy bFighting predicate in memory; no production rollback or game access',
                  map10011_runtime_points_and_definitions_equal=same, tests_run=result.testsRun,
                  failures=len(result.failures), errors=len(result.errors), output=stream.getvalue())
    (HERE / 'world_mob_boolean_legacy_comparison.json').write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in report.items() if k != 'output'}, ensure_ascii=False))
    print(stream.getvalue())


if __name__ == '__main__':
    main()
