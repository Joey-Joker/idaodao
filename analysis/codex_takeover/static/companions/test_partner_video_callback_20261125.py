"""离线复查原 GFx 字节范围并执行晋升按钮字节码；不连接客户端或服务器。"""
import json
import struct
import unittest
from compression import zstd
from trace_partner_video_callback_20261125 import OUT, digest
from inspect_gfx_abc import Reader


# 上轮已核实的 Quest 目标。这里把它们作为 UI 输入夹具，不能据此证明 native SetData 的映射。
QUEST_VIDEO_PAIRS = ((1, 10898, 122), (2, 3847, 205), (4, 10895, 123),
                    (5, 3844, 206), (7, 10938, 103), (8, 10901, 104))


def run_click(d, body, data, visible=True):
    """只支持原 method 184 使用的指令；遇到新指令立即失败。"""
    r = Reader(bytes.fromhex(body['code']))
    stack = []
    calls = []
    trace = []
    local0 = {'watchVideoBtn': {'visible': visible}}
    lexical = {'data': data, 'global': {'func_obj': 'media'}, 'ExternalInterface': 'native'}
    while r.p < len(r.b):
        offset = r.p
        op = r.u8()
        trace.append(offset)
        if op in (0xf0, 0xf1):
            r.u30()
        elif op == 0xef:
            r.u8(); r.u30(); r.u8(); r.u30()
        elif op == 0xd0:
            stack.append(local0)
        elif op == 0x30:
            stack.pop()
        elif op == 0x60:
            name = d['multinames'][r.u30()].split('::')[-1]
            stack.append(lexical[name])
        elif op == 0x66:
            name = d['multinames'][r.u30()].split('::')[-1]
            stack.append(stack.pop()[name])
        elif op == 0x76:
            stack.append(bool(stack.pop()))
        elif op == 0x2a:
            stack.append(stack[-1])
        elif op == 0x29:
            stack.pop()
        elif op == 0x26:
            stack.append(True)
        elif op == 0x24:
            stack.append(int.from_bytes(r.raw(1), 'little', signed=True))
        elif op == 0x2c:
            stack.append(d['strings'][r.u30()])
        elif op == 0xab:
            right, left = stack.pop(), stack.pop()
            stack.append(left == right)
        elif op in (0x12, 0x14):
            relative = int.from_bytes(r.raw(3), 'little', signed=True)
            if op == 0x12:
                branch = not stack.pop()
            else:
                right, left = stack.pop(), stack.pop()
                branch = left != right
            if branch:
                r.p += relative
        elif op == 0x4f:
            name = d['multinames'][r.u30()].split('::')[-1]
            count = r.u30()
            arguments = stack[-count:] if count else []
            if count:
                del stack[-count:]
            receiver = stack.pop()
            calls.append(dict(offset=offset, receiver=receiver, method=name, arguments=arguments))
        elif op == 0x47:
            assert not stack, stack
            return dict(calls=calls, instruction_offsets=trace)
        else:
            raise AssertionError(('unsupported opcode', hex(op), offset))
    raise AssertionError('missing returnvoid')


class PartnerVideoCallbackEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((OUT / 'scan_video_callback_20261125.json').read_text(encoding='utf8'))
        cls.block = json.loads((OUT / 'UI_312477859_video_callback_20261125.abc.json').read_text(encoding='utf8'))[0]
        cls.d = cls.block['abc']
        cls.body = next(b for b in cls.d['bodies'] if b['method'] == 184)

    def test_original_compressed_ranges_and_abc_method_ranges(self):
        from pathlib import Path
        body_count = 0
        with Path(self.report['source']).open('rb') as source:
            for row in self.report['hits']:
                with self.subTest(frame=row['offset']):
                    source.seek(row['offset'] - 4)
                    self.assertEqual(struct.unpack('<I', source.read(4))[0], row['compressed_size'])
                    blob = source.read(row['compressed_size'])
                    self.assertEqual(digest(blob), row['compressed_sha256'])
                    data = zstd.ZstdDecompressor().decompress(blob, max_length=1 << 30)
                    self.assertEqual(digest(data), row['sha256'])
                    self.assertEqual(data, (OUT / row['file']).read_bytes())
                    blocks = json.loads((OUT / row['file']).with_suffix('.abc.json').read_text(encoding='utf8'))
                    for block in blocks:
                        raw_abc = data[block['abc_offset']:block['abc_offset'] + block['abc_size']]
                        self.assertEqual(digest(raw_abc), block['abc_sha256'])
                        for body in block['abc']['bodies']:
                            self.assertEqual(raw_abc[body['offset']:body['offset'] + body['length']], bytes.fromhex(body['code']))
                            body_count += 1
        self.assertEqual(len(self.report['hits']), 44)
        print('verified original frames=44, ABC method byte ranges=' + str(body_count))

    def test_six_parameter_fixtures_call_immediately_in_original_order(self):
        traces = []
        for partner, quest, video in QUEST_VIDEO_PAIRS:
            with self.subTest(partner=partner, quest=quest, video=video):
                execution = run_click(self.d, self.body, dict(questId=quest, videoId=video, questState=0))
                self.assertEqual(execution['calls'], [
                    dict(offset=0x32, receiver='media', method='OpenWebBrowserWithUrl', arguments=[video]),
                    dict(offset=0x56, receiver='native', method='call',
                         arguments=['QSUIPartnerPromoteQuestPanel', 'RequestWatchVideo', quest, video]),
                ])
                traces.append(dict(partner_id=partner, quest_id=quest, video_parameter_fixture=video, execution=execution))
        evidence = dict(scope='original ABC method184 with synthetic UI inputs, not original native SetData or wire protocol', traces=traces)
        (OUT / 'six_parameter_execution_video_callback_20261125.json').write_text(
            json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf8')

    def test_completed_quest_reopens_media_without_repeat_notification(self):
        for partner, quest, video in QUEST_VIDEO_PAIRS:
            with self.subTest(partner=partner):
                execution = run_click(self.d, self.body, dict(questId=quest, videoId=video, questState=1))
                self.assertEqual(execution['calls'], [
                    dict(offset=0x32, receiver='media', method='OpenWebBrowserWithUrl', arguments=[video]),
                ])

    def test_missing_data_and_hidden_button_do_not_open_or_notify(self):
        self.assertEqual(run_click(self.d, self.body, None)['calls'], [])
        self.assertEqual(run_click(self.d, self.body, dict(questId=10898, videoId=122, questState=0), False)['calls'], [])


if __name__ == '__main__':
    unittest.main(verbosity=2)
