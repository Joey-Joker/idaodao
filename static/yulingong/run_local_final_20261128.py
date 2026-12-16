"""运行羽林宫全套与根目录印记专项，记录真实结果和本轮源码是否漂移。"""
import hashlib
import json
from pathlib import Path
import sys
import time
import unittest

CORE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(CORE))
SOURCES = (
    'native_yulingong.py', 'yulingong_state.py', 'travel_state.py',
    'native_purchase_store.py', 'native_travel.py', 'native_local_server.py',
    'tianbofu_dungeon.py', 'native_dungeon_runtime.py', 'native_dungeon_damage.py',
    'native_dungeon_units.py', 'native_dungeon_packets.py',
    'native_entry_skills.py', 'native_entry_runtime.py',
    'native_career_phase_bridge.py', 'native_career_action_owner.py',
    'native_career_speed_owner.py',
    'career_session.py', 'native_items.py', 'native_yulingong_reward.py',
    'native_inventory_discard.py',
    'yulingong_catalog.py', 'yulingong_protocol.py', 'yulingong_fire.py',
    'yulingong_affixes.py', 'yulingong_imprints.py', 'yulingong_smelter.py',
    'yulingong_combat.py', 'dungeon_journal.py', 'gm_core.py', 'gm_server.py',
    'gm_ui.js', 'gm_panel.html', 'achievement_events.py',
    'yulingong_season.py', 'yulingong_cycles.py', 'yulingong_final.py',
    'yulingong_growth.py', 'static/yulingong/growth_catalog.json',
    'yulingong_gear.py', 'yulingong_plans.py', 'yulingong_history.py',
    'yulingong_hunyuan.py', 'yulingong_team.py',
    'native_yulingong_hunyuan.py', 'native_yulingong_team.py',
    'native_yulingong_team_run.py', 'native_yulingong_team_entry.py',
    'native_yulingong_team_combat.py', 'native_yulingong_team_store.py',
    'native_raid_team.py',
    'static/yulingong/gear_catalog.json', 'static/yulingong/zhanli_catalog.json',
    'static/yulingong/hunyuan_catalog.json',
    'static/yulingong/local_season_rewards_20261128.json',
)
ROOT_TESTS = (
    'test_yulingong_local_imprints', 'test_yulingong_season',
    'test_yulingong_cycles', 'test_yulingong_runtime_failure', 'test_yulingong_team',
    'test_yulingong_team_host', 'test_yulingong_team_store',
    'test_yulingong_team_run',
)


def fingerprints():
    paths = [CORE / name for name in SOURCES]
    paths.extend(CORE / (name + '.py') for name in ROOT_TESTS)
    paths.extend(sorted((CORE / 'static/yulingong').glob('test_*.py')))
    return {str(path.relative_to(CORE)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in paths}


before = fingerprints()
started = time.monotonic()
loader = unittest.TestLoader()
suite = loader.discover(str(CORE / 'static/yulingong'), pattern='test_*.py')
for name in ROOT_TESTS:
    suite.addTests(loader.loadTestsFromName(name))
result = unittest.TextTestRunner(verbosity=1).run(suite)
after = fingerprints()
changed = [name for name in sorted(before.keys() | after.keys())
           if before.get(name) != after.get(name)]
report = dict(tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
              skipped=len(result.skipped), seconds=round(time.monotonic() - started, 3),
              source_changed=changed, sha256=after)
path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_suffix('.json')
path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf8')
print(json.dumps({k: v for k, v in report.items() if k != 'sha256'}, ensure_ascii=False), flush=True)
raise SystemExit(0 if result.wasSuccessful() and not changed and not result.skipped else 1)
