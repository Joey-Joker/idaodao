"""照性专用提交的原表、历史调用与当前持久化边界；不运行客户端。"""
from compression import zstd
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(__file__).with_name('gender_change_commit_evidence_20261127.json')


def original_tables():
    sys.path.insert(0, str(Path(__file__).parent))
    from decode_common_reward_ptt_20261112 import Reader, path_hash

    source = ROOT.parents[1] / 'SFC/TableBin.sfc'
    name = 'Cache/Data/Table/ChangeGenderCfgTable.bin'
    with source.open('rb') as stream:
        header = stream.read(12)
        magic, version, count = struct.unpack('<III', header)
        assert (magic, version, count) == (0x1a434653, 4, 11011)
        index = stream.read(count * 12)
        offsets = [offset for key, offset in struct.iter_unpack('<QI', index) if key == path_hash(name)]
        assert offsets == [49871745]
        stream.seek(offsets[0])
        compressed_size, = struct.unpack('<I', stream.read(4))
        compressed = stream.read(compressed_size)
    raw = zstd.decompress(compressed)
    assert hashlib.sha256(raw).hexdigest() == '8954a981c6f1011cf461692728a075b97d73ef652b28949952731c9912921dbf'
    reader = Reader(raw)
    assert reader.qname() == reader.qname() == 'ChangeGenderCfgTable'
    assert (reader.number('<H'), reader.number('<I'), reader.number('<H')) == (1, 1, 6)
    costs, countdown, behaviors = reader.field('vector'), reader.field('i32'), reader.field('vector')
    genders = {}
    for _ in range(reader.number('<I')):
        assert reader.number('<H') == 2
        career = reader.field('i32')
        assert career not in genders
        genders[career] = reader.field('vector')
    images = [reader.field('qstring'), reader.field('qstring')]
    tail_start = reader.pos
    assert reader.qname() == 'GameObj'
    assert reader.number('<H') == 2
    assert reader.field('qstring') == 'Data.Table.ChangeGenderCfgTable'
    object_flags = reader.number('<I')
    assert reader.pos == len(raw)
    cfg = dict(source=str(source), member=name, block_offset=offsets[0],
               index_sha256=hashlib.sha256(index).hexdigest(), compressed_size=compressed_size,
               compressed_sha256=hashlib.sha256(compressed).hexdigest(),
               decoded_size=len(raw), decoded_sha256=hashlib.sha256(raw).hexdigest(),
               decoded_hex=raw.hex(), cost_templates=costs, done_countdown_seconds=countdown,
               target_behavior_ids=behaviors, available_genders=genders, images=images,
               tail_offset=tail_start, gameobj_flags=object_flags)

    field_file = ROOT / 'static/equipment/timed_weapon_resources_20261112/item233_candidate_fields.json'
    item_file = ROOT / 'static/mall/general_item_resources_20261112/ItemTable_Retail_plain.bin'
    fields = json.loads(field_file.read_bytes())
    selected = ('dwStringID', 'szName', 'fCDLength', 'nGCDGroupIDArray', 'fGCDFactorArray',
                'fGCDLengthArray', 'UseCondition', 'OtherEffect', 'OtherClientEffect',
                'bCostItem', 'nCostItemid', 'nCostItemNumArray', 'nUseNum', 'nLimitLVMin',
                'enumExpireType', 'nExpireDuration')
    items = {}
    with item_file.open('rb') as stream:
        for tid, offset, size in ((2490231, 10200379, 1222), (2490232, 10201601, 1090)):
            stream.seek(offset)
            raw_row = stream.read(size)
            r = Reader(raw_row)
            assert r.number('<H') == len(fields) == 233
            row = {}
            for field in fields:
                kind, key = field['kind'], field['name']
                if key in ('ExpireCronArray', 'ExpireCron2Array'):
                    value = [r.field('qstring') for _ in range(r.number('<I'))]
                elif kind == 'f32':
                    value = r.number('<f')
                elif kind == 'fvector':
                    value = [r.number('<f') for _ in range(r.number('<I'))]
                else:
                    value = r.field(kind)
                row[key] = value
            assert r.pos == size and row['dwStringID'] == tid
            items[tid] = dict(source=str(item_file), offset=offset, size=size,
                              sha256=hashlib.sha256(raw_row).hexdigest(), raw_hex=raw_row.hex(),
                              fields={key: row[key] for key in selected})
    return dict(current_sfc_config=cfg, item_rows=items,
                item_field_schema=dict(path=str(field_file), sha256=hashlib.sha256(field_file.read_bytes()).hexdigest()))


def client_windows():
    sys.path.insert(0, str(ROOT / 'static'))
    import current_listen_static as capture

    requested = {
        'gender_submit_sender_complete': (0x1b949d0, 0x106),
        'gender_cooldown_check_prefix': (0x1b94c30, 0x11f),
        'gender_cooldown_rejection_label': (0x1b94d81, 0x30),
        'gender_main_career_check': (0x1b9508e, 0x2a),
        'gender_disguise_check': (0x1b951b4, 0x12),
        'gender_family_jiaren_check': (0x1b95234, 0x20),
        'generic_item_cooldown_lookup_prefix': (0x1b27460, 0x1f0),
        'gender_success_handler_complete': (0x2817010, 0x32a),
    }
    result = {}
    for name, (va, size) in requested.items():
        region = next(r for r in capture.MAP['regions'] if r['va'] <= va and va + size <= r['va'] + r['size'])
        offset = region['off'] + va - region['va']
        raw = capture.DUMP[offset:offset + size]
        assert raw == capture.rd(va, size)
        instructions = [dict(va=hex(i.address), bytes=i.bytes.hex(), mnemonic=i.mnemonic, operands=i.op_str)
                        for i in capture.MD.disasm(raw, va)]
        result[name] = dict(va=hex(va), dump_offset=offset, size=size, sha256=hashlib.sha256(raw).hexdigest(),
                            raw_hex=raw.hex(), decoded_size=sum(len(bytes.fromhex(i['bytes'])) for i in instructions),
                            instructions=instructions)
    return dict(source=dict(path=str(capture.DUMP_PATH), size=len(capture.DUMP),
                            sha256=hashlib.sha256(capture.DUMP).hexdigest(),
                            map_path=str(capture.MAP_PATH), map_sha256=hashlib.sha256(capture.MAP_PATH.read_bytes()).hexdigest()),
                windows=result, scope='历史客户端静态指令；全部窗口取自dump，不代表服务端代码或本次实时流量。')


if __name__ == '__main__':
    assert sys.dont_write_bytecode, '使用-B，禁止生成共享缓存'
    if OUTPUT.exists():
        raise FileExistsError(f'保留已有证据：{OUTPUT}')
    evidence = dict(schema='gender-change-commit-evidence-v1', recorded_at=datetime.now().astimezone().isoformat(),
                    tables=original_tables(), client=client_windows(),
                    proved=['当前SFC明确给出照性白名单，与历史ChangeGenderCfg一致；不能拿建角profiles替代',
                            '2490231/2490232分别有1800000/200毫秒个人冷却，三个共享组数组均为空',
                            '照性检查0x1B94D0C以所选道具ID调用0x1B27460；冷却不是仅由普通UseCondition推断',
                            '0x6DC5发送结构不包含冷却时间、CD键或旧道具转换指令',
                            '0x6DC6成功回调包含模型投影和本人UI刷新'],
                    unresolved=['本次有限证据没有覆盖服务端0x6DC5成功分支的CD写入调用，亦没有对应成功0x4269/0x4268样本',
                                '因此尚不能把原ItemTable时长直接等同于专用确认成功后实际写入的CD键、起算或旧丹归一化策略',
                                '现有存档ready_at只接受native_inventory_store.COOLDOWNS；两个照性ID都未登记，礼盒CD表也无这两个ID'],
                    next_evidence='同一角色一次2490231成功0x6DC5的完整0x6DC6及0x4269/0x4268、操作前后CD与重登CD；或对应服务端成功分支写入调用。')
    OUTPUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(json.dumps(dict(output=str(OUTPUT), cfg_sha256=evidence['tables']['current_sfc_config']['decoded_sha256'],
                          windows=len(evidence['client']['windows'])), ensure_ascii=False))
