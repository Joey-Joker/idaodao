"""事件50001的原表、历史客户端读取链和本地缺口；不定义未知回调算法。"""
from copy import deepcopy
import json
from pathlib import Path
import re
import struct
import sys
from types import SimpleNamespace
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'static/mall'))

from decode_wardrobe_requirements_20261118 import read_table, SOURCE
from achievement_events import record
from achievement_catalog import catalog, referenced_requirement_ids
from calendar_statistic_protocol import build_statistic_counter
from native_medal_challenges import catalogue, record_statistics
from static.mall.emulate_empty_actor import CPU, OUTPUT, m
from static import test_mall_calendar_followup_20261125 as followup
from static.test_mall_calendar_followup_20261125 import DAILY, opcode

REQUIREMENTS = {7001, 7202}
MEDAL = ROOT / 'static/mall/medal_resources'


class CalendarEvent50001EvidenceTests(unittest.TestCase):
    def test_original_sfc_names_battlefield_statistic_and_keeps_type9_separate(self):
        with SOURCE.open('rb') as stream:
            magic, version, count = struct.unpack('<4sII', stream.read(12))
            self.assertEqual((magic, version), (b'SFC\x1a', 4))
            index = dict(struct.iter_unpack('<QI', stream.read(count * 12)))
            retail, source = read_table(stream, index, 'Retail', 0x1400800)
            glamour, _ = read_table(stream, index, 'glamour', 0x400)
        self.assertEqual(source['sha256'], 'd00d470e6230263def0c663d110358574c1c4404a137ce6d2a92641e29675e77')
        matched = {key for key, row in retail.items()
                   if row['eAchvReqType'] == 212 and row['iAchvReqParam1'] == 50001}
        self.assertEqual(matched, REQUIREMENTS)
        self.assertFalse(any(row['eAchvReqType'] == 212 and row['iAchvReqParam1'] == 50001
                             for row in glamour.values()))
        for key, description in ((7001, '【新秀战令】打坐'), (7202, '【新秀战令】打坐测试2')):
            row = retail[key]
            self.assertEqual((row['eTimeType'], row['eCountType'], row['strDesc']), (0, 0, description))
            self.assertFalse(row['achvReqCondition'])
            self.assertTrue(all(row[f'iAchvReqParam{i}'] == 0 for i in range(2, 7)))
            self.assertEqual(row, catalog()['requirements'][str(key)])
        self.assertEqual({key for key, row in retail.items()
                          if row['eAchvReqType'] == 9 and row['iAchvReqParam1'] == 50001},
                         {14590, 14594})
        enums = json.loads((ROOT / 'static/achievements/enums.json').read_bytes())
        self.assertEqual(enums['E_ACHVREQ_FINISH_BATTLE_FIELD_EVENT'], 212)

    def test_saved_challenge_and_achievement_definitions_do_not_reference_these_conditions(self):
        self.assertFalse(REQUIREMENTS & referenced_requirement_ids())
        for filename, expected in (('MedalChallengeNewplayerTable_757496595.xml', 155),
                                   ('MedalChallengeNewplayerTable_634231250.xml', 143),
                                   ('MedalChallengeNewplayerTable_2328664273.xml', 143)):
            with self.subTest(source=filename):
                raw = (MEDAL / filename).read_bytes()
                with (ROOT.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as stream:
                    stream.seek(int(filename.rsplit('_', 1)[1].split('.')[0]))
                    self.assertEqual(stream.read(len(raw)), raw)
                text = raw.decode('utf8')
                rows = [dict(re.findall(r'(\w+)="([^"]*)"', match.group(1)))
                        for match in re.finditer(r'<m_Items\s+([^>]*\biID="[^"]*"[^>]*)>', text)]
                self.assertEqual(len(rows), expected)
                related = {int(value) for row in rows
                           for value in row.get('iRelatedStt', '').split(';') if value}
                related.update(int(value) for value in re.findall(r'<iRelatedSttArray\s+v="(\d+)"', text))
                self.assertFalse(REQUIREMENTS & related)
                self.assertNotIn('打坐', text)
        rows = json.loads((MEDAL / 'MedalChallengeTable_93912756.xml.rows.json').read_bytes())['rows']
        self.assertEqual(len(rows), 6133)
        self.assertFalse(any(REQUIREMENTS & {int(value) for value in row['attributes'].get('iRelatedStt', '').split(';') if value}
                             for row in rows))

    def test_current_generic_achievement_and_ordinary_medal_recorders_are_noops(self):
        state = SimpleNamespace(achievements={'evidence': 'unchanged'},
                                medal_challenges={}, medal_challenge_progress={})
        before = deepcopy(vars(state))
        record(state, 212, (50001,), 100)
        self.assertEqual(vars(state), before)
        groups, challenges = catalogue()
        self.assertEqual(len(challenges), 78)
        self.assertFalse(any(row.statistic in REQUIREMENTS for row in challenges.values()))
        _, start, end = next(iter(groups.values()))
        record_statistics(state, {7001: 100, 7202: 100}, (start + end) / 2)
        self.assertEqual(vars(state), before)

    def test_historical_type212_getter_reads_requirement_id_keyed_values(self):
        selector = m.rd(0x1F0E814 + 212, 1)[0]
        target = m.IB + struct.unpack('<I', m.rd(0x1F0E65C + selector * 4, 4))[0]
        self.assertEqual((selector, target), (2, 0x1F0D75B))
        self.assertEqual(m.rd(0x1F0C142, 11).hex(), '418b16488bcfe843ecffff')
        # 仅解释历史机器码；人工链表区分条件ID与事件ID，不模拟服务器事件。
        for requirement, value in ((7001, 37), (7202, 62), (50001, 777)):
            with self.subTest(requirement=requirement):
                cpu = CPU(b'')
                nodes = [OUTPUT + 0x1000 + i * 0x100 for i in range(3)]
                cpu.write(OUTPUT + 0x208, 1, 1)
                cpu.write(OUTPUT + 0x10, nodes[0], 8)
                for i, (key, stored) in enumerate(((7001, 37), (7202, 62), (50001, 777))):
                    cpu.write(nodes[i], nodes[i + 1] if i < 2 else OUTPUT + 0x10, 8)
                    cpu.write(nodes[i] + 0x10, key, 4)
                    cpu.write(nodes[i] + 0x18, stored, 8)
                    cpu.write(nodes[i] + 0x20, 1, 1)
                cpu.put('rdx', requirement)
                cpu.run(0x1F0AD90)
                self.assertEqual(cpu.get('rax'), value)

    def test_1d6c_packet_roundtrips_through_original_decoder(self):
        for requirement, absolute in ((7001, 37), (7202, 62)):
            with self.subTest(requirement=requirement):
                packet = build_statistic_counter(requirement, absolute)
                self.assertEqual(opcode(packet), 0x1D6C)
                cpu = CPU(packet[12:])
                self.assertEqual(cpu.run(0x3BF5860), (0, 12))
                self.assertEqual([cpu.read(OUTPUT + offset, 4) for offset in (0, 4, 8)],
                                 [requirement, 0, absolute])

    def test_current_daily_success_replay_and_reload_leave_event_pending(self):
        # 复用临时角色夹具，只执行本缺口探针，不运行其既有整套测试。
        followup.MallCalendarFollowupTests.setUpClass()
        case = followup.MallCalendarFollowupTests()
        self.addCleanup(case.doCleanups)
        case.setUp()
        case.buy(daily=2)
        before = deepcopy(case.mall.store.state)
        request = case.packet(DAILY, 50001)
        for _ in range(2):
            packets = case.use(request)
            case.success(packets, DAILY)
            self.assertFalse(any(opcode(packet) == 0x1D6C for packet in packets))
        self.assertEqual(case.count(DAILY), 1)
        self.assertEqual(case.mall.store.state.actor_experience['current'], 400000)
        pending = [row['pending_side_event'] for event, row in case.events if event == 'daily_calendar_committed']
        self.assertEqual(pending, [[50001, 100]])
        case.open('b' * 32)
        for field in ('achievements', 'medal_challenges', 'medal_challenge_progress', 'weekly_calendar'):
            self.assertEqual(getattr(case.mall.store.state, field), getattr(before, field))
        self.assertEqual(case.count(DAILY), 1)
        self.assertEqual(len(case.mall.store.state.daily_calendar['history']), 1)


if __name__ == '__main__':
    unittest.main()
