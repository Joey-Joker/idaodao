"""只读复核原载体；在纯 Python 中解释保存的编码/解码指令，不执行客户端。"""
import ast
import html
import json
import re
import struct
import sys
from pathlib import Path

from trace_partner_native_bridge_20261126 import Image, OUT, sha, save

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path[:0] = [str(HERE.parent / 'mall'), str(HERE.parent / 'skills')]
import emulate_empty_actor as emulator
from emulate_empty_actor import CPU, OUTPUT, STREAM
from native_names import lookup
import quest_protocol

RESOURCE = HERE / 'partner_promotion_display_resource_evidence_20261125.json'
EXPECTED = {
    1: (10898, 122, 10899, 14065, 517175),
    2: (3847, 205, 3848, 14068, 517178),
    4: (10895, 123, 10896, 14066, 517176),
    5: (3844, 206, 3845, 14067, 517177),
    7: (10938, 103, 10939, 14063, 517173),
    8: (10901, 104, 10902, 14064, 517174),
}
MEDIA = {103: 'liumeiti/quwuyizong1.mp4', 104: 'liumeiti/xiaodaorenzonga.mp4',
         122: '离玉堂篇.mp4', 123: '韩莹莹篇.mp4',
         205: 'liumeiti/Partner_SuXiaoBai_1.mp4', 206: 'liumeiti/Partner_LanZheng_2.mp4'}


def resources():
    evidence = json.loads(RESOURCE.read_text(encoding='utf8'))
    fixtures = []
    with Path(evidence['source']).open('rb') as source:
        for key, row in evidence['groups'].items():
            source.seek(row['offset'])
            raw = source.read(row['size'])
            assert sha(raw) == row['sha256'] == sha(row['xml'].encode('utf8'))
            group = dict(re.findall(r'(\w+)="([^"]*)"',
                                    re.search(r'<mQuestGroups dwQuestGroupId=[^>]+>', row['xml'])[0]))
            goals = {}
            for quest in row['quests']:
                for goal in quest['children']:
                    if goal['tag'] == 'request':
                        attrs = goal['attributes']
                        if attrs['enumGoal'] in ('QRT_PARTNER_PROMOTE_WATCH_VIDEO', 'QRT_COMPLETE_EVENT'):
                            goals[attrs['enumGoal']] = (int(quest['attributes']['dwQuestID']), attrs)
            video_quest, video = goals['QRT_PARTNER_PROMOTE_WATCH_VIDEO']
            story_quest, story = goals['QRT_COMPLETE_EVENT']
            partner = int(key)
            actual = (video_quest, int(video['nGoalParam2']), story_quest,
                      int(story['dwGoalParam1']), int(story['nGoalParam2']))
            assert actual == EXPECTED[partner]
            assert int(video['dwGoalParam1']) == partner
            fixtures.append(dict(partner=partner, video_quest=actual[0], video_id=actual[1],
                                 story_quest=actual[2], completion_event=actual[3], plane_id=actual[4],
                                 source=dict(path=evidence['source'], offset=row['offset'],
                                             size=row['size'], sha256=row['sha256'],
                                             original_evidence_id=row['evidence_id']),
                                 group_fields={name: group[name] for name in
                                               ('dwQuestGroupId', 'enumGroupType', 'enumGroupStoryType',
                                                'enumGroupPlayType')}))
    assert {f['partner'] for f in fixtures} == set(EXPECTED)
    return fixtures


def encode_body(quest_id, kind, reward_mask, poison):
    cpu = CPU(b'')
    destination = OUTPUT + 0x10000
    cpu.write(STREAM, destination, 8)
    cpu.write(STREAM + 16, 64, 8)
    cpu.write(OUTPUT, quest_id, 4)
    cpu.write(OUTPUT + 4, kind, 1)
    cpu.write(OUTPUT + 5, poison, 8)
    cpu.write(OUTPUT + 13, reward_mask, 4)
    cpu.reg.update(rcx=OUTPUT, rdx=STREAM)
    code, cursor = cpu.run(0x3a8b0d0)
    assert code == 0
    return cpu.bytes(destination, cursor)


def encode_envelope(mid, fields, trace=False):
    cpu = CPU(b'')
    destination, length = OUTPUT + 0x10000, OUTPUT + 0x20000
    actor, header8, sequence = 0x1000000012345, 0x10203040, 0x1234
    for offset, value, size in ((0, 0x2dca3f, 4), (4, mid, 4), (8, header8, 4),
                                (12, sequence, 4), (16, actor, 8), (24, mid, 4)):
        cpu.write(OUTPUT + offset, value, size)
    for offset, value, size in fields:
        cpu.write(OUTPUT + 28 + offset, value, size)
    cpu.reg.update(rcx=OUTPUT, rdx=destination, r8=128, r9=length)
    visited = []
    original_instruction = emulator.instruction

    def record(va):
        ins = original_instruction(va)
        visited.append(ins)
        return ins

    if trace:
        emulator.instruction = record
    try:
        code, _ = cpu.run(0x3cf19f0)
    finally:
        emulator.instruction = original_instruction
    assert code == 0
    wire = cpu.bytes(destination, cpu.read(length, 8))
    assert wire[:28] == struct.pack('>IIIIQI', len(wire), mid, header8, sequence, actor, mid)
    # No meaning is assigned here to the tested header8 integer or role-state selectors.
    return wire, cpu.calls, visited


def check_ranges(image):
    checked = []
    for path in sorted(OUT.glob('*_native_bridge_20261126.json')):
        if path.name.startswith(('verification_', 'conclusions_', 'fixtures_')):
            continue
        data = json.loads(path.read_text(encoding='utf8'))
        for row in data if isinstance(data, list) else []:
            if not isinstance(row, dict) or not {'source', 'length', 'sha256', 'bytes'} <= row.keys():
                continue
            raw, source = image.rd(row['source']['va'], row['length'])
            assert source == row['source']
            assert raw.hex() == row['bytes'] and sha(raw) == row['sha256'], path.name
            checked.append(dict(file=path.name, va=hex(source['va']), bytes=len(raw)))
    return checked


def check_bridge(image):
    signatures = {
        0x3337d81: '448b680c',       # nGoalParam2 -> r13d
        0x3337e29: '44892b',         # r13d -> videoId UI value
        0x3337dc7: '8b680c',         # nGoalParam2 -> ebp
        0x3337e6b: '892b',           # ebp -> eventId UI value
        0x4d23ae3: '4883c10c',       # QuestRequest reflection field offset
        0x35a0221: 'e81a3ceafe',     # handler -> generic commit
        0x35a025f: 'e9dc60ebfe',     # handler -> local trigger tracker
        0x2443f26: 'ba781b0000',     # normal commit opcode
        0x35a02e0: 'baf4030000',     # EnterEvent opcode
        0x35a02e9: '41b904000000',   # EnterEvent native body size
    }
    for va, expected in signatures.items():
        assert image.rd(va, len(bytes.fromhex(expected)))[0].hex() == expected, hex(va)
    assert struct.unpack('<Q', image.rd(0x57757b0, 8)[0])[0] == 0x35a00c0
    assert image.string(0x5772f90)['text'] == 'RequestWatchVideo'
    assert image.string(0x5772fa8)['text'] == 'EnterEvent'
    assert image.string(0x52b4d68)['text'] == 'nGoalParam2'
    return dict(signatures=[hex(v) for v in signatures], vtable='0x5775588',
                dispatch_slot='0x228', dispatch='0x35a00c0')


def check_media(image):
    evidence = json.loads((OUT / 'media_resource_native_bridge_20261126.json').read_text(encoding='utf8'))
    tables = []
    attributes = None
    for table in evidence['objects']:
        with Path(table['path']).open('rb') as source:
            source.seek(table['offset'])
            raw = source.read(table['size'])
            assert raw == Path(table['extracted_path']).read_bytes()
            assert sha(raw) == table['sha256']
            current = {}
            for row in table['selected']:
                source.seek(row['offset'])
                original_row = source.read(row['size'])
                assert sha(original_row) == row['sha256']
                offset = row['offset'] - table['offset']
                assert original_row == raw[offset:offset + row['size']]
                parsed = {key: html.unescape(value) for key, value in
                          re.findall(r'(\w+)="([^"]*)"', original_row.decode('utf8'))}
                assert parsed == row['attributes']
                video_id = int(parsed['nId'])
                expected_url = ('https://wuxia.qq.com/ingame/preview_video.html?videoid='
                                'http://down.qq.com/wuxia/' + MEDIA[video_id])
                assert parsed['url'] == expected_url
                current[video_id] = parsed
            assert set(current) == set(MEDIA)
            if attributes is not None:
                assert current == attributes
            attributes = current
            tables.append(dict(offset=table['offset'], sha256=sha(raw), selected_rows=len(current)))
    assert len(tables) == 2
    for pointer, expected in ((0x641f440, 0x558e148), (0x641f448, 0x25a6f90),
                              (0x5327010, 0x558e148), (0x5327018, 0x2171900)):
        assert struct.unpack('<Q', image.rd(pointer, 8)[0])[0] == expected
    assert image.string(0x558e148)['text'] == 'OpenWebBrowserWithUrl'
    signatures = {0x25a6fe6: 'e9453ab2ff', 0x25a6fef: 'e93c3ab2ff',
                  0x20caa7a: 'e8717ec602', 0x20cadc6: '498d4d08',
                  0x20cae14: 'e867faffff', 0x20ca942: 'e859bd0101',
                  0x4d32c7d: '4883c108'}
    for va, expected in signatures.items():
        assert image.rd(va, len(bytes.fromhex(expected)))[0].hex() == expected, hex(va)
    return dict(tables=tables, urls=attributes, registration_pairs=2,
                signatures=[hex(v) for v in signatures], remote_fetch=False, playback_test=False)


def check_entry_state(image, fixtures):
    signatures = {0x2f77d11: '8b88a0000000', 0x2f77d17: '894b44',
                  0x2f77d1a: '8b88a4000000', 0x2f77d20: '894b48',
                  0x2f77d23: '8b80a8000000', 0x2f77d29: '89434c',
                  0x2445fbb: '8b4048', 0x2445fc2: '83f802',
                  0x2f79e71: '8b404c', 0x4d2558f: '33d2',
                  0x4d25c00: 'ba01000000', 0x4d25d20: 'ba01000000'}
    for va, expected in signatures.items():
        assert image.rd(va, len(bytes.fromhex(expected)))[0].hex() == expected, hex(va)
    source_path = HERE.parents[1] / 'native_force_quick.py'
    raw = source_path.read_bytes()
    tree = ast.parse(raw.decode('utf-8-sig'))
    method = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == 'snapshot')
    call = next(n.value for n in method.body if isinstance(n, ast.Return))
    assert isinstance(call.func, ast.Name) and call.func.id == 'build_snapshot'
    assert {arg.arg for arg in call.keywords} == {'accepted', 'committed', 'groups'}
    cases = []
    for fixture in fixtures:
        fields = fixture['group_fields']
        group_id = int(fields['dwQuestGroupId'])
        quest_id = fixture['video_quest']
        assert tuple(fields[k] for k in ('enumGroupType', 'enumGroupStoryType', 'enumGroupPlayType')) == (
            'QUEST_TYPE_SEQUENCE', 'QUEST_STORY_TYPE_BRANCH', 'QUEST_PLAY_TYPE_NORMAL')
        accepted = quest_protocol.AcceptedQuest(quest_id, group_id, 1764115200, 1, 0, 1,
                                               (0,) * 8, 150, 0, 0)
        packet = quest_protocol.build_snapshot(0x1000000012345, 1764115200, accepted=(accepted,))
        assert packet[4:12] == struct.pack('>II', 0x6c3, 0x6c3)
        wire = packet[12:]
        cpu = CPU(wire)
        assert cpu.run(0x3ace3a0) == (0, len(wire))
        q = OUTPUT + 12
        assert [cpu.read(q + offset, size) for offset, size in
                ((0xd484, 4), (0xd488, 1), (0xd499, 1))] == [0, 0, 0]
        # Run the actual group-story branch suffix, starting after group resolution.
        branch = CPU(b'')
        branch.reg.update(rax=OUTPUT, rdi=group_id)
        branch.write(OUTPUT + 0x48, 1, 4)
        assert branch.run(0x2445fbb)[0] == 0
        cases.append(dict(partner=fixture['partner'], group=group_id, quest=quest_id,
                          group_type=1, story_type=1, play_type=0,
                          native_group_quick_candidate=0, decoded_quick_fields=[0, 0, 0],
                          derived_entry_kind=0, source='current snapshot defaults plus native predicates'))
    return dict(cases=cases, source=dict(path=str(source_path), sha256=sha(raw),
                                       call_line=call.lineno),
                actual_live_actor_observed=False,
                condition='5 requires the resolved quest in quick_quest_arr; otherwise 6 requires its group count >0 in astQuick_random_qgroup_arr; else 0. BRANCH=1 excludes 4.')


def main():
    image = Image()
    fixtures = resources()
    save('fixtures', fixtures)
    result = dict(method='bounded pure-Python interpretation of saved x64 instructions; no client execution',
                  bridge=check_bridge(image), media=check_media(image),
                  entry_state=check_entry_state(image, fixtures), source_ranges=check_ranges(image),
                  resources=len(fixtures), commit_cases=[], enter_cases=[], executed_paths=[],
                  negative_short_commit=0, negative_short_enter=0, hypothesis_falsifications=[])
    instructions = {}
    for fixture in fixtures:
        quest, video = fixture['video_quest'], fixture['video_id']
        for kind in (0, 4, 5, 6):
            # Poison the unused native union with nonzero video-shaped values.
            body = encode_body(quest, kind, 0, (video << 32) | 0xa1b2c3d4)
            assert body == struct.pack('>IBI', quest, kind, 0)
            decoder = CPU(body)
            assert decoder.run(0x3a8b150) == (0, 9)
            assert decoder.read(OUTPUT, 4) == quest
            assert decoder.read(OUTPUT + 4, 1) == kind
            assert decoder.read(OUTPUT + 13, 4) == 0
            for size in range(len(body)):
                assert CPU(body[:size]).run(0x3a8b150)[0] != 0
                result['negative_short_commit'] += 1
            result['commit_cases'].append(dict(partner=fixture['partner'], kind=kind, body=body.hex(),
                                               memory_bytes=17, wire_bytes=9, union_poison=hex(video)))
        body = encode_body(quest, 0, 0x12345678, video)
        assert body == struct.pack('>IBI', quest, 0, 0x12345678)
        wire, calls, visited = encode_envelope(0x1b78, ((0, quest, 4),), fixture['partner'] == 1)
        assert len(wire) == 37 and wire[28:] == struct.pack('>IBI', quest, 0, 0)
        assert any(call[1] == '0x3a8b0d0' for call in calls)
        if visited:
            result['executed_paths'].append(dict(mid='0x1b78', calls=calls,
                                                 instructions=[hex(ins.address) for ins in visited], wire=wire.hex()))
            instructions.update({ins.address: ins for ins in visited})
        hypothetical = struct.pack('>IBII', quest, 0, video, 0)
        decoder = CPU(hypothetical)
        assert decoder.run(0x3a8b150) == (0, 9)
        assert decoder.read(OUTPUT + 13, 4) == video
        assert wire[28:] != hypothetical
        result['hypothesis_falsifications'].append(dict(partner=fixture['partner'],
            rejected_hypothesis='u32 quest; u8 kind; u32 video; u32 reward',
            hypothesis= hypothetical.hex(), actual=wire[28:].hex(), native_cursor=9,
            observed='Hypothetical video bytes become reward_mask; four trailing bytes remain.'))
        plane = fixture['plane_id']
        wire, calls, visited = encode_envelope(0x3f4, ((0, plane, 4),), fixture['partner'] == 1)
        assert len(wire) == 32 and wire[28:] == struct.pack('>i', plane)
        decoder = CPU(wire[28:])
        decoder.reg.update(rcx=STREAM, rdx=OUTPUT)
        assert decoder.run(0x38e83d0) == (0, 4)
        assert decoder.read(OUTPUT, 4) == plane
        for size in range(4):
            decoder = CPU(wire[28:28 + size])
            decoder.reg.update(rcx=STREAM, rdx=OUTPUT)
            assert decoder.run(0x38e83d0)[0] != 0
            result['negative_short_enter'] += 1
        result['enter_cases'].append(dict(partner=fixture['partner'], plane_id=plane,
                                          completion_event=fixture['completion_event'],
                                          body=wire[28:].hex(), total_bytes=len(wire)))
        if visited:
            result['executed_paths'].append(dict(mid='0x3f4', calls=calls,
                                                 instructions=[hex(ins.address) for ins in visited], wire=wire.hex()))
            instructions.update({ins.address: ins for ins in visited})
    result['opcode_names'] = {hex(mid): lookup(mid) for mid in (0x1b78, 0x1b81, 0x3f4, 0x555c)}
    ranges = []
    for va, ins in sorted(instructions.items()):
        assert image.rd(va, ins.size)[0] == bytes(ins.bytes), hex(va)
        if ranges and va == ranges[-1][0] + ranges[-1][1]:
            ranges[-1][1] += ins.size
        else:
            ranges.append([va, ins.size])
    save('executed_codec_ranges', [image.instructions(va, size) for va, size in ranges])
    result['scope_limit'] = ('Synthetic inputs validate native codec layout, not live traffic, playback completion, '
                             'actor-dependent entry selection, server quest acceptance, or story completion.')
    save('verification', result)
    print('PASS: 6 original resource ranges; class bridge/dataflow; 24 commit round trips; '
          '216 short commit negatives; 6 nonzero reward masks; 12 full native envelopes; '
          '6 EnterEvent round trips; 24 short EnterEvent negatives; 6 video-field hypotheses falsified; '
          '2 original media tables/12 rows; 2 media registration pairs; '
          '6 native snapshot quick-field decodes and BRANCH predicate suffixes.')


if __name__ == '__main__':
    main()
