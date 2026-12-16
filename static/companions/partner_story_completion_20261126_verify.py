"""解释保存的剧情/任务 codec；只写本轮独立取证目录。"""
import hashlib
import json
import re
import struct
import sys
from compression import zstd
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUSINESS = HERE.parents[1]
ROOT = BUSINESS.parents[1]
OUT = HERE / 'partner_story_completion_20261126'
sys.path[:0] = [str(HERE.parent / 'mall'), str(HERE.parent / 'skills'), str(HERE.parent / 'dungeons'), str(BUSINESS)]
import emulate_empty_actor as emu
import native_names
from partner_story_completion_20261126_trace import Image, DUMP_PATH, EXE_PATH, MAP_PATH
from quest_protocol import build_events
from extract_single_longshoushan import xml as parse_original_xml


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def write_json(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf8')


def check_sources():
    evidence = json.loads((HERE / 'partner_promotion_display_resource_evidence_20261125.json').read_text(encoding='utf8'))
    result = []
    with Path(evidence['source']).open('rb') as source:
        for partner, group in evidence['groups'].items():
            source.seek(group['offset'])
            raw = source.read(group['size'])
            assert sha(raw) == group['sha256']
            tree = parse_original_xml(raw)
            quests = [q for q in group['quests'] if any(c['tag'] == 'request' and c['attributes'].get('enumGoal') == 'QRT_COMPLETE_EVENT' for c in q['children'])]
            assert len(quests) == 1
            retained = quests[0]
            nodes = [n for n in tree.iter() if n.attrib.get('dwQuestID') == retained['attributes']['dwQuestID']]
            assert len(nodes) == 1
            quest = nodes[0]
            requests = [n for n in quest.iter('request') if 'enumGoal' in n.attrib]
            assert len(requests) == 1
            request = requests[0].attrib
            assert request['enumGoal'] == 'QRT_COMPLETE_EVENT'
            assert request['requestIndex'] == '0'
            assert request == next(c['attributes'] for c in retained['children'] if c['tag'] == 'request')
            result.append(dict(partner_id=int(partner), quest_id=int(quest.attrib['dwQuestID']),
                               event_id=int(request['dwGoalParam1']), plane_id=int(request['nGoalParam2']),
                               request_index=0, original_request=request,
                               auto_accept=quest.attrib['bAutoAccept'], auto_commit=quest.attrib['bAutoCommit'],
                               finish_event=quest.attrib['finishEvent'], q_finish_event=quest.attrib['q_finishEvent'],
                               source=dict(path=evidence['source'], offset=group['offset'], size=group['size'], sha256=sha(raw))))
    assert sorted(r['event_id'] for r in result) == list(range(14063, 14069))
    index = json.loads((HERE.parent / 'dungeons/event_chain/common_logic/index.json').read_text(encoding='utf8'))
    frames = {45503603, 97935668, 97959731, 97916870, 97903964, 60972220, 97945721, 155254789}
    sources = []
    with (ROOT / 'SFC/Common.sfc').open('rb') as carrier:
        for row in index['lua_sources']:
            if row['frame'] not in frames or Path(row['archive']).name.lower() != 'common.sfc':
                continue
            path = HERE.parent / 'dungeons/event_chain/common_logic' / row['file']
            local = path.read_bytes()
            carrier.seek(row['frame'] - 4)
            length = struct.unpack('<I', carrier.read(4))[0]
            assert 0 < length <= 16 * 1024 * 1024
            compressed = carrier.read(length)
            raw = zstd.ZstdDecompressor().decompress(compressed, max_length=128 * 1024 * 1024)
            assert raw == local and sha(raw) == row['sha256'] and len(raw) == row['bytes']
            matches = []
            offset = 0
            for number, line in enumerate(raw.splitlines(keepends=True), 1):
                if any(s in line for s in (b'AddRewardID', b'GetEventRewardCfg', b'_G.OnEventFinish', b'NormalUI_OpenUI')):
                    matches.append(dict(line=number, offset=offset, text=line.decode('utf8').rstrip()))
                offset += len(line)
            event = re.search(rb'DEventInstance\("INSTANCE\.(\d+)"\)', raw)
            sources.append(dict(path=str(path), archive=str(ROOT / 'SFC/Common.sfc'), frame=row['frame'],
                                compressed_size=length, compressed_sha256=sha(compressed), size=len(raw),
                                sha256=sha(raw), event_id=int(event[1]) if event else None, matches=matches))
    assert len(sources) == len(frames)
    write_json('verified_original_resource_rows.json', dict(quests=result, lua=sources))
    return result


def main():
    OUT.mkdir(exist_ok=True)
    image = Image()
    cases = []
    instructions = {}
    original_instruction = emu.instruction
    original_name_instruction = native_names.instruction

    def observed(va, provider):
        ins = provider(va)
        raw, source = image.rd(va, ins.size)
        assert bytes(ins.bytes) == raw
        instructions[va] = dict(va=va, source=source, bytes=raw.hex(), sha256=sha(raw),
                                mnemonic=ins.mnemonic, operands=ins.op_str)
        return ins

    emu.instruction = lambda va: observed(va, original_instruction)
    native_names.instruction = lambda va: observed(va, original_name_instruction)

    def decode(va, body, label, expected=0):
        cpu = emu.CPU(body)
        status, used = cpu.run(va)
        assert status == expected & 0xffffffff, (label, hex(status), used, cpu.tail)
        if status == 0:
            assert used == len(body), (label, used, len(body))
        cases.append(dict(label=label, operation='decode', entry=hex(va), body=body.hex(),
                          result=status if status < 0x80000000 else status - 0x100000000, consumed=used, steps=cpu.steps))
        return cpu

    def encode(va, fields, wanted, label, capacity=None, expected=0):
        cpu = emu.CPU(b'')
        target = emu.OUTPUT + 0x10000
        cpu.write(emu.STREAM, target, 8)
        cpu.write(emu.STREAM + 16, len(wanted) if capacity is None else capacity, 8)
        for offset, value, size in fields:
            cpu.write(emu.OUTPUT + offset, value, size)
        status, used = cpu.run(va)
        assert status == expected & 0xffffffff, (label, hex(status), used, cpu.tail)
        raw = cpu.bytes(target, used)
        if status == 0:
            assert raw == wanted, (label, raw.hex(), wanted.hex())
        cases.append(dict(label=label, operation='encode', entry=hex(va), result=status if status < 0x80000000 else status - 0x100000000,
                          body=raw.hex(), produced=used, steps=cpu.steps))
        return cpu

    quests = check_sources()
    names = {}
    for opcode, expected in ((0x1196, 'SCENE_MSGID_EVENT_RECORD_RSP'), (0x1197, 'SCENE_MSGID_EVENT_CHANGE'),
                              (0x1be5, 'QMI_EVENT_NOTIFY'), (0x54ed, 'MSGID_REWARD_INFO_NOTIFY')):
        names[hex(opcode)] = native_names.lookup(opcode)
        assert names[hex(opcode)] == expected
    for row in quests:
        event, quest = row['event_id'], row['quest_id']
        for state in (1, 2):
            body = struct.pack('>HB', event, state)
            encode(0x3b09130, [(0, event, 2), (2, state, 1)], body, f'event_{event}_status_{state}')
            cpu = decode(0x3b09140, body, f'event_{event}_status_{state}')
            assert cpu.read(emu.OUTPUT, 2) == event and cpu.read(emu.OUTPUT + 2, 1) == state
        for value in (0, 1):
            body = struct.pack('>iBIBiB', 1, 1, quest, 0, value, 0)
            fields = [(0, 1, 4), (4, 1, 1), (5, quest, 4), (9, 0, 1), (10, value, 4), (14, 0, 1)]
            encode(0x3a89d40, fields, body, f'quest_{quest}_absolute_{value}')
            cpu = decode(0x3a89e10, body, f'quest_{quest}_absolute_{value}')
            assert cpu.read(emu.OUTPUT, 4) == 1 and cpu.read(emu.OUTPUT + 4, 1) == 1
            assert cpu.read(emu.OUTPUT + 5, 4) == quest and cpu.read(emu.OUTPUT + 9, 1) == 0
            assert cpu.read(emu.OUTPUT + 10, 4) == value and cpu.read(emu.OUTPUT + 14, 1) == 0
            packet = build_events([(1, (quest, 0, value, None))])
            assert packet[12:] == body
        # 同一绝对值的重放形状一致；不解释/冒充完整客户端任务容器运行。
        body = struct.pack('>i', 2) + struct.pack('>BIBiB', 1, quest, 0, 1, 0) * 2
        cpu = decode(0x3a89e10, body, f'quest_{quest}_repeated_absolute_fixture')
        assert cpu.read(emu.OUTPUT + 4 + 0x1e2 + 6, 4) == 1
    event_ids = sorted(row['event_id'] for row in quests)
    for count in (0, 6, 1024):
        entries = [(event_ids[i % 6], 2) for i in range(count)]
        body = struct.pack('>H', count) + b''.join(struct.pack('>HB', *entry) for entry in entries)
        fields = [(0, count, 2)] + [(2 + i * 3 + off, v, size) for i, (event, state) in enumerate(entries) for off, v, size in ((0, event, 2), (2, state, 1))]
        encode(0x3b08ec0, fields, body, f'full_event_record_count_{count}')
        cpu = decode(0x3b08f80, body, f'full_event_record_count_{count}')
        assert cpu.read(emu.OUTPUT, 2) == count
        for i, (event, state) in enumerate(entries):
            assert cpu.read(emu.OUTPUT + 2 + i * 3, 2) == event
            assert cpu.read(emu.OUTPUT + 4 + i * 3, 1) == state
    decode(0x3b08f80, struct.pack('>H', 1025), 'full_count_exceeds_1024', expected=-7)
    encode(0x3b08ec0, [(0, 1025, 2)], b'\0\0', 'full_encode_count_exceeds_1024', expected=-7)
    for length in range(3):
        decode(0x3b09140, bytes.fromhex('36ef02')[:length], f'event_mark_truncated_{length}', expected=-2)
    decode(0x3b08f80, bytes.fromhex('000636ef02'), 'full_record_truncated', expected=-2)
    for count, error in ((-1, -6), (11, -7)):
        decode(0x3a89e10, struct.pack('>i', count), f'qmi_invalid_count_{count}', expected=error)
    for length in range(15):
        body = struct.pack('>iBIBiB', 1, 1, quests[0]['quest_id'], 0, 1, 0)[:length]
        decode(0x3a89e10, body, f'qmi_counter_truncated_{length}', expected=-2)
    encode(0x3b09130, [(0, 14063, 2), (2, 2, 1)], bytes.fromhex('36ef02'), 'event_encode_short_buffer', capacity=2, expected=-1)
    unknown_status = decode(0x3b09140, struct.pack('>HB', 14063, 3), 'codec_allows_status_3_without_business_semantics')
    assert unknown_status.read(emu.OUTPUT + 2, 1) == 3
    # 通用奖励展示通知的独立结构样本，不声称六剧情实际发送。
    for template in (0, 1):
        body = struct.pack('>ihii5i', 25, template, 2, 0, 11, 22, 33, 44, 55)
        fields = [(0, 25, 4), (4, template, 2), (6, 2, 4), (10, 0, 4)]
        fields += [(0x78e + i * 4, value, 4) for i, value in enumerate((11, 22, 33, 44, 55))]
        if template == 0:
            encode(0x3b1c290, fields, body, 'generic_reward_four_extra_words_hypothesis_rejected', capacity=30, expected=-1)
        encode(0x3b1c290, fields, body, f'generic_reward_empty_template_{template}')
        cpu = decode(0x3b1c3a0, body, f'generic_reward_empty_template_{template}')
        assert cpu.read(emu.OUTPUT, 4) == 25 and cpu.read(emu.OUTPUT + 4, 2) == template
        assert cpu.read(emu.OUTPUT + 6, 4) == 2 and cpu.read(emu.OUTPUT + 10, 4) == 0
        for i, value in enumerate((11, 22, 33, 44, 55)):
            assert cpu.read(emu.OUTPUT + 0x78e + i * 4, 4) == value
    for count, error in ((-1, -6), (97, -7)):
        decode(0x3b1c3a0, struct.pack('>ihii', 25, 0, 2, count), f'generic_reward_invalid_count_{count}', expected=error)
    for length in (0, 13, 14, 33):
        body = struct.pack('>ihii5i', 25, 0, 2, 0, 11, 22, 33, 44, 55)[:length]
        decode(0x3b1c3a0, body, f'generic_reward_truncated_{length}', expected=-2)

    emu.instruction = original_instruction
    native_names.instruction = original_name_instruction
    write_json('codec_interpreted_instructions.json', dict(method='Python interpretation of saved x64 instructions; no native execution or process access',
                instruction_count=len(instructions), instructions=[instructions[va] for va in sorted(instructions)]))
    old_path = HERE / 'partner_native_bridge_20261126/manifest_native_bridge_20261126.json'
    old = json.loads(old_path.read_text(encoding='utf8'))
    old_results = []
    for row in old['files']:
        raw = Path(row['path']).read_bytes()
        assert len(raw) == row['size'] and sha(raw) == row['sha256'], row['path']
        old_results.append(dict(path=row['path'], sha256=sha(raw), unchanged=True))
    write_json('previous_delivery_integrity.json', dict(manifest=str(old_path), manifest_sha256=sha(old_path.read_bytes()), checked=len(old_results), files=old_results))
    write_json('verification.json', dict(method='saved-codec offline instruction interpretation and original byte source checks',
               names=names, partners=quests, cases=cases, case_count=len(cases), instruction_count=len(instructions),
               previous_delivery_files_unchanged=len(old_results),
               limits=['counter=1 is a protocol fixture, not proof of QRT_COMPLETE_EVENT threshold',
                       'no original server stage/finish trigger or live packet sequence recovered',
                       'codec acceptance is not event-runtime or client-UI completion; generic reward fixtures do not prove use by the six stories',
                       'status=3 fixture establishes only byte acceptance; consumer status1/2 branches supply semantics']))
    message = (f'PASS: {len(quests)} original quest/event mappings; 8 original Common frames byte/hash verified; '
               f'{len(cases)} codec cases; {len(instructions)} source-bound interpreted instructions; '
               f'{len(old_results)} previous delivery files unchanged. No production changes or native execution.\n')
    (OUT / 'verification.log').write_text(message, encoding='utf8')
    print(message, end='')


if __name__ == '__main__':
    main()
