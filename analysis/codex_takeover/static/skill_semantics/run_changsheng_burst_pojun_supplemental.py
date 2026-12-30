"""Run source-stable 破军 distinct-player cap and sequence-immunity checks."""
import datetime
import hashlib
import io
import json
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from static.skill_semantics.verify_changsheng_current import PRODUCTION

SOURCES = sorted(set(PRODUCTION + [
    'native_bianfu_local_bridge.py',
    'static/skill_semantics/test_player_combat_changsheng_burst.py',
    'static/skill_semantics/test_changsheng_mechanics.py',
    'static/skill_semantics/test_player_combat_session.py',
    'static/world_mobs/test_world_mob_runtime.py',
    'static/skill_semantics/player_daosheng_20261117/test_boundaries.py',
    'static/skill_semantics/verify_changsheng_current.py',
    'static/skill_semantics/run_changsheng_burst_pojun_supplemental.py',
]))
PLAYER_TESTS = [
    'static.skill_semantics.test_player_combat_changsheng_burst.ChangshengBurstPlayerTests.' + name
    for name in (
        'test_two_hits_on_one_duel_opponent_do_not_grant_bonus',
        'test_two_distinct_opponents_grant_one_bonus_across_both_phases',
        'test_pojun_caps_bonus_after_six_extra_distinct_player_hits',
        'test_final_wave_keeps_sequence_immunity_until_every_player_ack_is_installed',
    )
]
RULE_TESTS = [
    'static.skill_semantics.test_changsheng_mechanics.ChangShengTests.'
    'test_burst_receiver_owner_keeps_sequence_immunity_cleanup_with_actual_final_wave'
]
TESTS = PLAYER_TESTS + RULE_TESTS


def hashes():
    return {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in SOURCES}


def main():
    before = hashes()
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    timer = time.monotonic()
    suite = unittest.defaultTestLoader.loadTestsFromNames(TESTS)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    elapsed = time.monotonic() - timer
    after = hashes()
    changed = [path for path in SOURCES if before[path] != after[path]]
    successful = result.wasSuccessful() and not changed and result.testsRun == len(TESTS) and not result.skipped
    report = {
        'schema': 'changsheng-burst-pojun-supplemental-regression-v1',
        'started_at': started,
        'command': 'python -B static/skill_semantics/run_changsheng_burst_pojun_supplemental.py',
        'career': 12,
        'root': 11150401,
        'knack_group': 11312100,
        'description': '惊尘寰释放过程中获得霸体效果，并在命中多名玩家目标时获得额外凤仪值',
        'scope': '公共帮战及切磋实际玩家连接的两段命中ACK、最终波最后玩家ACK安装前霸体有效与安装后清理，以及纯规则受方owner到期清理；数值按明确LOCAL规则；不写真实存档、不验证客户端表现',
        'tests': TESTS,
        'player_tests': PLAYER_TESTS,
        'rule_tests': RULE_TESTS,
        'tests_run': result.testsRun,
        'test_suite_successful': result.wasSuccessful(),
        'successful': successful,
        'seconds': elapsed,
        'source_sha256_before': before,
        'source_sha256_after': after,
        'source_stable': before == after,
        'changed_sources': changed,
        'failure_count': len(result.failures),
        'error_count': len(result.errors),
        'skipped': [(test.id(), reason) for test, reason in result.skipped],
        'output': output.getvalue(),
        'verified': [
            'repeated hits on one player do not grant a second distinct-player reward',
            'two distinct actual player ACKs across both phases grant one extra Fengyi reward',
            'seven distinct actual player targets reach but do not exceed the LOCAL 25-point cap',
            'same-cast sequence immunity remains active before the final player ACK installs and is cleaned after install',
            'successful final-wave ACK completion leaves no burst armor status or same-cast immunity lease',
            'pure-rule receiver-owned final hit or miss retains the mechanic status, then expiry removes it without a source-side immunity-end action',
        ],
        'boundaries': [
            'the +5 per extra player and 25-point cap are explicit offline LOCAL values, not recovered server coefficients',
            'other PvP modes and native client animation are not covered',
        ],
    }
    path = ROOT / 'static/skill_semantics/changsheng_burst_pojun_supplemental_regression_20261123.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps({key: report[key] for key in ('tests_run', 'successful', 'seconds', 'source_stable', 'failure_count', 'error_count')}, ensure_ascii=False))
    if output.getvalue():
        print(output.getvalue())
    return 0 if successful else 1


if __name__ == '__main__':
    raise SystemExit(main())
