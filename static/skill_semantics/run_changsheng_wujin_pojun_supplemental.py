"""无·烬劫破军多人增伤的当前真人受方专项回归。"""
from pathlib import Path
import datetime
import hashlib
import io
import json
import sys
import time
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

PLAYER_TESTS = [
    'static.skill_semantics.test_player_combat_changsheng_pojun.ChangshengCorePojunTests.' + name
    for name in (
        'test_core_multiplayer_and_wujin_award_only_distinct_successful_acks',
        'test_second_target_failures_preserve_first_ack_and_award_bonus_once',
        'test_core_and_wujin_seven_players_hit_real_bonus_caps',
        'test_wujin_committed_ack_survives_source_prepare_failure_and_replay_once',
    )
]
SOURCES = [
    'native_changsheng_mechanics.py',
    'native_player_combat_service.py',
    'native_player_combat_changsheng_pojun.py',
    'native_player_combat_phase.py',
    'native_player_combat_damage.py',
    'native_player_combat_transfer.py',
    'native_player_combat_relation.py',
    'native_player_combat_receiver.py',
    'static/skill_semantics/test_player_combat_changsheng_pojun.py',
    'static/skill_semantics/run_changsheng_wujin_pojun_supplemental.py',
]


def hashes():
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCES}


def test_ids(suite):
    found = []
    for item in suite:
        if isinstance(item, unittest.TestCase):
            found.append(item.id())
        else:
            found.extend(test_ids(item))
    return found


if __name__ == '__main__':
    before = hashes()
    started = datetime.datetime.now(datetime.timezone.utc).isoformat()
    timer = time.monotonic()
    suite = unittest.defaultTestLoader.loadTestsFromNames(PLAYER_TESTS)
    selected = test_ids(suite)
    assert len(selected) == len(set(selected)) == len(PLAYER_TESTS)
    stream = io.StringIO()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    after = hashes()
    changed = [path for path in SOURCES if before[path] != after[path]]
    successful = result.wasSuccessful() and not changed
    report = dict(
        schema='changsheng-wujin-pojun-damage-supplemental-regression-v1',
        started_at=started,
        seconds=time.monotonic() - timer,
        root=11150001,
        knack_group=11316100,
        description='沐火归灵和无·烬劫在命中多名玩家目标时伤害提升，命中玩家数量越多伤害越高。',
        tests=selected,
        tests_run=result.testsRun,
        test_suite_successful=result.wasSuccessful(),
        successful=successful,
        source_stable=not changed,
        failures=[dict(test=test.id(), traceback=trace) for test, trace in result.failures],
        errors=[dict(test=test.id(), traceback=trace) for test, trace in result.errors],
        skipped=[(test.id(), reason) for test, reason in result.skipped],
        source_sha256_before=before,
        source_sha256_after=after,
        changed_sources=changed,
        scope='离线真实双连接公共帮战真人受方与临时Store；覆盖两目标增伤、七目标封顶、第二受方Store失败重试及源方ACK提交后重放；不代表其他PvP模式或客户端接受。',
        verified=[
            '两个不同敌对真人完成接触与伤害ACK；每多1名+10%为LOCAL规则，倍率由2.0验证为2.2。',
            '七个实际命中真人按+50%增伤封顶，倍率由2.0验证为3.0。',
            '第二受方Store失败保留首个已提交ACK，重试后只结算一次。',
            '受方已提交ACK而源方准备失败时，ACK保留；重试与重放不重复伤害或领奖励。',
        ],
        boundaries=['原始装饰描述没有提供倍率；每额外真人+10%、封顶+50%是明确标注的LOCAL数值规则。',
                    '其他PvP模式与客户端输入、动画和最终伤害显示仍未验证。'],
        environment='真实双连接player-combat Entry与临时Stores；无实时客户端、无真实存档写入。',
    )
    path = ROOT / 'static/skill_semantics/changsheng_wujin_pojun_supplemental_20261124.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    path.with_suffix('.log').write_text(stream.getvalue(), encoding='utf8')
    print(json.dumps({key: report[key] for key in
                      ('tests_run', 'successful', 'source_stable', 'seconds', 'changed_sources')},
                     ensure_ascii=False))
    if not successful:
        print(stream.getvalue()[-16000:])
    raise SystemExit(0 if successful else 1)
