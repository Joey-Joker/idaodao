"""验证长生凤灵格挡反击的真人伤害、重试与重放。"""
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

TESTS = [
    'static.skill_semantics.test_player_combat_changsheng_followups.'
    'ChangshengFollowupPlayerTests.' + name
    for name in (
        'test_guard_counter_reuses_learned_qiwu_source_on_receiver',
        'test_guard_counter_receiver_store_failure_retries_consumed_window_once',
    )
]
SOURCES = [
    'native_changsheng_current_source.py',
    'native_changsheng_mechanics.py',
    'native_career_description_selection.py',
    'native_career_phase_sources.py',
    'native_career_sequence.py',
    'native_player_combat_damage.py',
    'native_player_combat_phase.py',
    'native_player_combat_receiver.py',
    'native_player_combat_relation.py',
    'native_player_combat_service.py',
    'native_player_combat_skills.py',
    'native_player_combat_transfer.py',
    'native_player_combat_weiming.py',
    'static/skill_semantics/test_player_combat_changsheng_followups.py',
    'static/skill_semantics/test_player_combat_session.py',
    'static/skill_semantics/run_changsheng_guard_counter_supplemental.py',
    'static/world_mobs/test_world_mob_runtime.py',
]


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCES}


if __name__ == '__main__':
    before = hashes()
    started = datetime.now(timezone.utc).isoformat()
    timer = time.monotonic()
    suite = unittest.defaultTestLoader.loadTestsFromNames(TESTS)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    after = hashes()
    changed = [name for name in SOURCES if before[name] != after[name]]
    successful = (result.wasSuccessful() and result.testsRun == len(TESTS)
                  and not result.skipped and not changed)
    report = dict(
        schema='changsheng-guard-counter-supplemental-regression-v1',
        started_at=started,
        career=12,
        root=11151301,
        description='格挡成功后凤灵姿态下再次按格挡可后撤，后撤后可追加一次格挡反击。',
        scope='离线真实双连接受方；反击消耗guard_counter后仍从当前已签名、已付款阶段记录取证；受方Store失败重试与请求重放各只结算一次。LOCAL沿已学11150301系数并以500cm半径选敌。不含实机动画或其他PvP模式。',
        tests=TESTS,
        tests_run=result.testsRun,
        successful=successful,
        source_stable=before == after,
        changed_sources=changed,
        failures=[dict(test=test.id(), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=test.id(), traceback=trace) for test, trace in result.errors],
        skipped=[(test.id(), reason) for test, reason in result.skipped],
        seconds=time.monotonic() - timer,
        source_sha256_before=before,
        source_sha256_after=after,
        output=stream.getvalue(),
        verified=[
            '格挡架势成功受击后，再按格挡后撤并开放窗口；第三次按格挡以原栖梧伤害行投影结算到真人受方。',
            '伤害阶段request绑定施法者、目标、root/phase、流水号、代次、场景和来源快照。',
            '已付款施放记录标记branch=counter；不要求已被起手正确消耗的guard_counter仍存在。',
            '受方Store失败时不提交伤害，重试后产生一次ACK/伤害，重放不再结算。',
        ],
        boundaries=[
            '反击缺少原服数值，沿已学11150301系数及500cm是明确LOCAL规则。',
            '仅覆盖离线双连接真实真人受方；游戏客户端表现及其他PvP模式未验证。',
        ],
    )
    path = ROOT / 'static/skill_semantics/changsheng_guard_counter_supplemental_20261124.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    path.with_suffix('.log').write_text(stream.getvalue(), encoding='utf8')
    print(json.dumps({key: report[key] for key in
                      ('tests_run', 'successful', 'source_stable', 'seconds', 'changed_sources')},
                     ensure_ascii=False))
    if not successful:
        print(stream.getvalue()[-12000:])
    raise SystemExit(0 if successful else 1)
