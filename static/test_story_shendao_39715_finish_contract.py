"""39715 finishEvent标准客户端提交契约；隔离阶段夹具，不是fresh链。"""
import copy
import hashlib
import json
from pathlib import Path
import struct
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import quest_protocol as q
import story_opening as story

ROOT = Path(story.__file__).resolve().parent
OUT = ROOT / 'tmp/story_shendao_39715_finish_contract'
FINISH = ('AddNpcTalkTime(10123071,"我在琉璃场，有事相告。",3,3,"voice_shendaorenwu-a-03") '
          'AddSelfTalkTime("是孙长老！快去琉璃场。",3,4,"voice_WJshendaorenwu-a-02")')


def original_child():
    audit = json.loads((ROOT / 'static/story_wudu_shendao_route_source_audit.json').read_text('utf8'))
    child = next(c for c in audit['source']['quests']['39615']['children'] if c['quest'] == 39715)
    with Path(audit['source']['table']).open('rb') as stream:
        stream.seek(child['offset'])
        raw = stream.read(child['end_offset'] - child['offset'])
    assert hashlib.sha256(raw).hexdigest() == child['sha256']
    return ET.fromstring(raw.replace(b'[XlsProp]', b'XlsProp'))


class Shendao39715FinishContractTests(unittest.TestCase):
    def test_exact_source_and_native_bridge_copy_select_commit_not_accept(self):
        from static.calendar import protocol_quest_event_verify as native
        emu = native.emu
        child = original_child()
        self.assertEqual(child.attrib['finishEvent'], FINISH)
        self.assertEqual([child.attrib[k] for k in ('acceptEvent','q_acceptEvent','q_finishEvent')], ['', '', ''])
        self.assertNotIn('finishEventClient', child.attrib)
        self.assertNotIn(39715, story.PRESENTATION_ON_ACCEPT)
        fields = json.loads((ROOT / 'static/calendar/resources_force_quest_reflection_fields.json').read_text('utf8'))
        self.assertTrue(any(r['name']=='finishEvent' and r['offset']==0x20 for r in fields))
        self.assertTrue(any(r['name']=='commitEvent' and r['offset']==0x5a8 for r in fields))
        cpu = emu.CPU(b'')
        bridge, empty, finish, finish_client = (emu.OUTPUT+n for n in (0x10000,0x20000,0x21000,0x22000))
        stack = cpu.get('rsp')
        cpu.write(stack+0x28, bridge, 8)
        # +28是独立finishEventClient字段；用不同哨兵证明没有串到finishEvent。
        for offset,value in ((0x18,empty),(0x20,finish),(0x28,finish_client),(0x30,empty),(0x38,empty)):
            cpu.write(bridge+offset,value,8)
        for index,value in enumerate(FINISH.encode('utf8')+b'\0'):
            cpu.write(finish+index,value,1)
        native.run_until(cpu,0x4d15110,0x4d15165)
        row = stack+0x1d0
        self.assertEqual(cpu.read(row+0x5a8,8), finish)
        self.assertEqual(cpu.read(row+0x5b8,8), empty)
        self.assertEqual(cpu.read(row+0x5c8,8), finish_client)
        self.assertEqual(cpu.read(row+0x5d0,8), empty)
        self.assertEqual(cpu.read(row+0x5e0,8), empty)

    def test_original_success_gate_and_commit_script_pass_exact_finish_text(self):
        from static.calendar import protocol_quest_event_verify as native
        emu = native.emu
        for ret in (0,-1):
            cpu = emu.CPU(b'')
            packet = emu.OUTPUT+0x10000
            cpu.reg['r14'] = packet
            cpu.write(packet+8,ret,4)
            native.run_until(cpu,0x1d6ad68,0x1d6ad73 if ret==0 else 0x1d6b15b)
        self.assertEqual(emu.instruction(0x1d6afe7).op_str,'0x24473a0')
        self.assertEqual(emu.instruction(0x244769d).op_str,'0x26671b0')
        self.assertEqual(emu.instruction(0x266734f).op_str,'0x19a55e0')
        cpu = emu.CPU(b'')
        wrapper, owner, row, script = (emu.OUTPUT+n for n in (0x30000,0x31000,0x32000,0x33000))
        cpu.reg.update(rax=wrapper,rbp=emu.STACK+0x70000)
        cpu.write(wrapper,owner,8)
        cpu.write(owner+0x18,row,8)
        cpu.write(row+0x5a8,script,8)
        raw = original_child().attrib['finishEvent'].encode('utf8')
        for index,value in enumerate(raw+b'\0'):
            cpu.write(script+index,value,1)
        native.run_until(cpu,0x2447645,0x2447674)
        self.assertEqual(cpu.get('rdx'),script)
        self.assertEqual(cpu.get('r8'),script+len(raw))
        self.assertEqual(cpu.bytes(cpu.get('rdx'),len(raw)),raw)

    def test_counter_finish_client_is_distinct_and_empty_branch_skips_lua(self):
        from static.calendar import protocol_quest_event_verify as native
        emu = native.emu
        self.assertNotIn('finishEventClient', original_child().attrib)
        self.assertEqual(emu.instruction(0x2443ccb).op_str,'0x1e6f950')
        cpu = emu.CPU(b'')
        row = emu.OUTPUT+0x40000
        cpu.write(cpu.get('rsp')+0x40,row,8)
        native.run_until(cpu,0xe7ca6d,0xe7ca80)
        self.assertEqual(cpu.read(row+0x5c8,8),cpu.read(0x680b160,8))
        cpu.write(row+0x61a,1,1)
        cpu.reg['rax'] = row
        native.run_until(cpu,0x1e6f99d,0x1e6fb6c)

    def test_formal_session_single_success_failure_retry_and_cold_duplicate(self):
        from static.test_story_shendao_39615_child_restore import Shendao39615SessionTests
        case = Shendao39615SessionTests()
        self.addCleanup(case.doCleanups)
        case.legacy(1)
        flow = case.flow
        self.assertEqual(flow.store.state.story_opening['quest'],39715)
        frames = []

        def record(label, packets):
            frames.append(dict(label=label, packets=[dict(opcode=hex(int.from_bytes(p[4:8],'big')), hex=p.hex()) for p in packets]))
            return packets

        # counter同步只完成本地ordinal0；对话原arg仍为1，不产生成功提交回包。
        packets = record('npc_talk_arg1',flow.talk(39715,1,2282))
        self.assertIn(q.build_events([(1,(39715,0,1,None))]),packets)
        self.assertNotIn(q.COMMIT_RSP,[int.from_bytes(p[4:8],'big') for p in packets])
        before = copy.deepcopy(flow.store.state)
        raw = flow.store.path.read_bytes()
        with patch('native_purchase_store._replace_purchase_bytes',side_effect=OSError('39715 finish contract write failure')):
            packets = record('failed_submit',flow.submit(39715,-1))
        self.assertEqual(flow.store.state,before)
        self.assertEqual(flow.store.path.read_bytes(),raw)
        self.assertIn(q.SNAPSHOT,[int.from_bytes(p[4:8],'big') for p in packets])
        record('cold_reload_after_failure',case.reload())
        self.assertEqual(flow.store.state.story_opening['bits'],1)
        packets = record('successful_submit',flow.submit(39715))
        response = q.build_result(q.COMMIT_RSP,39715,0)
        self.assertEqual(packets.count(response),1)
        snapshot_index = next(i for i,p in enumerate(packets) if int.from_bytes(p[4:8],'big')==q.SNAPSHOT)
        self.assertLess(packets.index(response),snapshot_index)
        self.assertEqual(flow.store.state.story_opening['quest'],39615)
        self.assertIs(flow.store.state.story_opening['shendao_39615_reported'],True)
        for name in ('wallets','actor_experience','items','equipped'):
            self.assertEqual(getattr(flow.store.state,name),getattr(before,name))
        case.unchanged(lambda:record('duplicate_submit',flow.submit(39715,-1)))
        record('cold_reload_after_success',case.reload())
        case.unchanged(lambda:record('cold_duplicate_submit',flow.submit(39715,-1)))
        all_packets = [bytes.fromhex(p['hex']) for frame in frames for p in frame['packets']]
        self.assertEqual(all_packets.count(response),1)
        self.assertNotIn(39715,story.PRESENTATION_ON_ACCEPT)
        # 原Lua自发台词，无需服务端另发该文本或语音串。
        for text in ('我在琉璃场，有事相告。','是孙长老！快去琉璃场。','voice_shendaorenwu-a-03','voice_WJshendaorenwu-a-02'):
            self.assertFalse(any(text.encode('utf8') in p for p in all_packets))
        OUT.mkdir(exist_ok=True)
        (OUT/'formal_packets.json').write_text(json.dumps(dict(
            scope='正式Session/临时Store阶段夹具；旧bits1迁移到39715，不是fresh连续回放',
            one_success_response=True, frames=frames),ensure_ascii=False,indent=2)+'\n',encoding='utf8')


if __name__=='__main__':
    unittest.main()
