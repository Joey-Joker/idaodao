"""Run the five source-stable 祭仙风破军 player-receiver checks."""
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

SOURCES = [
    'native_changsheng_mechanics.py',
    'native_player_combat_changsheng_blood.py',
    'native_player_combat_phase.py',
    'native_player_combat_service.py',
    'native_player_combat_transfer.py',
    'native_player_combat_damage.py',
    'native_player_combat_receiver.py',
    'native_player_combat_control.py',
    'native_career_public_combat.py',
    'native_career_mechanic_state.py',
    'native_career_mechanic_facts.py',
    'static/skill_semantics/test_player_combat_changsheng_blood.py',
    'static/skill_semantics/test_player_combat_session.py',
]
TESTS = [
    'static.skill_semantics.test_player_combat_changsheng_blood.ChangshengBloodPlayerTests.' + name
    for name in (
        'test_paid_second_player_kill_grants_fifty_once_after_ack',
        'test_normal_second_player_kill_grants_only_stage_fengyi',
        'test_fengling_first_player_kill_does_not_grant_pojun_reward',
        'test_receiver_store_retry_does_not_install_control_or_reward_early',
        'test_source_prepare_failure_retains_actual_kill_ack_and_rewards_once',
    )
]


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
    report = {
        'schema': 'changsheng-blood-pojun-supplemental-regression-v1',
        'started_at': started,
        'command': 'python -B static/skill_semantics/run_changsheng_blood_pojun_supplemental.py',
        'career': 12,
        'root': 11151401,
        'knack_group': 11311100,
        'description': '祭仙风魄重伤玩家目标时，将会增加50点凤仪。',
        'scope': 'two real connection owners, signed public family-war hit and kill ACK, actual receiver/source temporary Stores; no live client or real save',
        'tests': TESTS,
        'tests_run': result.testsRun,
        'successful': result.wasSuccessful(),
        'seconds': elapsed,
        'source_sha256_before': before,
        'source_sha256_after': after,
        'source_stable': before == after,
        'failure_count': len(result.failures),
        'error_count': len(result.errors),
        'output': output.getvalue(),
        'verified': [
            'paid Fengling second-phase real player kill commits +50 Fengyi once after receiver ACK',
            'normal stance and first Fengling phase do not receive the Po +50 reward',
            'receiver Store failure commits neither target state nor source reward before retry',
            'source prepare failure preserves the actual committed kill ACK and retry/replay rewards only once',
            'branch mapping is an explicitly identified LOCAL mapping; only the actual verified scope is public family war',
        ],
        'boundaries': [
            'other PvP modes and native client animation are not covered',
        ],
    }
    path = ROOT / 'static/skill_semantics/changsheng_blood_pojun_supplemental_regression_20261123.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps({key: report[key] for key in ('tests_run', 'successful', 'seconds', 'source_stable', 'failure_count', 'error_count')}, ensure_ascii=False))
    if output.getvalue():
        print(output.getvalue())
    return 0 if report['successful'] and report['source_stable'] and report['tests_run'] == len(TESTS) else 1


if __name__ == '__main__':
    raise SystemExit(main())
