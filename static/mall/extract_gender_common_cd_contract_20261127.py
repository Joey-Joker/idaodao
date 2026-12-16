"""有界恢复照性所复用的公共CD契约；仅保存证据，不改策略或存档。"""
import ast
from datetime import datetime
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(__file__).with_name('gender_common_cd_contract_20261127.json')


def runtime_rows():
    source = ROOT / 'static/feature_resources/runtime_20261029_084929/items.jsonl'
    selected = {}
    overrides = []
    wanted = {2002018, 2220250, 2490231, 2490232}
    keys = ('kind', 'index', 'pointer', 'id', 'name', 'useNum', 'skillEffect',
            'cooldown', 'cooldownVectors')
    for number, raw in enumerate(source.read_bytes().splitlines(), 1):
        row = json.loads(raw)['payload']
        if row['kind'] == 'native_skill_item_cd_table':
            assert row['count'] == len(row['rows'])
            overrides.append(dict(line=number, line_sha256=hashlib.sha256(raw).hexdigest(), payload=row))
        if row['kind'] == 'native_item_resource' and row['id'] in wanted:
            assert row['id'] not in selected
            selected[row['id']] = dict(line=number, line_sha256=hashlib.sha256(raw).hexdigest(),
                                      payload={key: row[key] for key in keys})
    assert set(selected) == wanted and len(overrides) == 1
    assert {r['itemId'] for r in overrides[0]['payload']['rows']} == {33350001, 33350002}
    identity = source.with_name('identity.json')
    observer = ROOT / 'static/items/read_item_resources.js'
    return dict(path=str(source), sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                identity=json.loads(identity.read_bytes()), identity_sha256=hashlib.sha256(identity.read_bytes()).hexdigest(),
                observer=dict(path=str(observer), sha256=hashlib.sha256(observer.read_bytes()).hexdigest()),
                override_table=overrides[0], items=selected,
                scope='既有只读运行时资源快照，不是本轮运行、原服交易或成功流量。')


def client_windows():
    sys.path.insert(0, str(ROOT / 'static'))
    import current_listen_static as capture

    requested = {
        'selected_cost_getter_call': (0x1b94d06, 11),
        'item_getter_complete': (0x1b27460, 0x221),
        'group_helper_complete': (0x1b27690, 0x25b),
        'common_cd_consumer_complete': (0x1d1ba10, 0x1eb),
    }
    windows = {}
    for name, (va, size) in requested.items():
        region = next(r for r in capture.MAP['regions'] if r['va'] <= va and va+size <= r['va']+r['size'])
        offset = region['off'] + va - region['va']
        raw = capture.DUMP[offset:offset+size]
        assert raw == capture.rd(va, size)
        instructions = [dict(va=hex(i.address), bytes=i.bytes.hex(), mnemonic=i.mnemonic, operands=i.op_str)
                        for i in capture.MD.disasm(raw, va)]
        if instructions:
            assert sum(len(bytes.fromhex(i['bytes'])) for i in instructions) == size
        windows[name] = dict(va=hex(va), dump_offset=offset, size=size, raw_hex=raw.hex(),
                             sha256=hashlib.sha256(raw).hexdigest(), instructions=instructions)
    # 该数据VA不在历史text dump中；单独标明当前PE来源，不混成历史字节。
    scale_va = 0x582e3e4
    scale_raw = capture.PE.get_data(scale_va-capture.IB, 4)
    assert len(scale_raw) == 4
    return dict(path=str(capture.DUMP_PATH), sha256=hashlib.sha256(capture.DUMP).hexdigest(),
                map_path=str(capture.MAP_PATH), map_sha256=hashlib.sha256(capture.MAP_PATH.read_bytes()).hexdigest(),
                scale=struct.unpack('<f', scale_raw)[0],
                scale_source=dict(path=str(capture.EXE_PATH), va=hex(scale_va),
                                  file_offset=capture.PE.get_offset_from_rva(scale_va-capture.IB),
                                  raw_hex=scale_raw.hex(), sha256=hashlib.sha256(capture.EXE_PATH.read_bytes()).hexdigest(),
                                  scope='当前PE常量，与历史getter引用地址相同；不声称历史dump保存了该数据页。'),
                windows=windows, scope='历史客户端VA，全部按保存dump映射取字节；不调用客户端或原服务器。')


def local_contract():
    requests = {
        'native_recovery_medicine.py': ('handle',),
        'native_purchase_store.py': ('commit_role_edit', 'PurchaseStore._legacy_shell'),
        'native_item_cooldowns.py': ('build_item_cooldown', 'build_restore_cooldown'),
        'native_inventory_store.py': ('decode',),
        'native_gameplay.py': ('Items.decorate_replies',),
    }
    result = {}
    for name, functions in requests.items():
        source = ROOT / name
        raw = source.read_bytes()
        text = raw.decode('utf-8-sig')
        lines = text.splitlines()
        found = {}
        tree = ast.parse(text)
        entries = [(n.name,n) for n in tree.body if isinstance(n,ast.FunctionDef)]
        entries += [(f'{n.name}.{f.name}',f) for n in tree.body if isinstance(n,ast.ClassDef)
                    for f in n.body if isinstance(f,ast.FunctionDef)]
        for name_in_source,node in entries:
            if name_in_source in functions:
                found[name_in_source] = dict(first_line=node.lineno, last_line=node.end_lineno,
                                            source='\n'.join(lines[node.lineno-1:node.end_lineno]))
        assert set(found) == set(functions)
        result[name] = dict(path=str(source), sha256=hashlib.sha256(raw).hexdigest(), functions=found)
    return result


if __name__ == '__main__':
    assert sys.dont_write_bytecode, '使用-B，禁止生成共享缓存'
    if OUTPUT.exists():
        raise FileExistsError(f'保留已有证据：{OUTPUT}')
    previous = Path(__file__).with_name('gender_change_commit_evidence_20261127.json')
    evidence = dict(
        schema='gender-common-cd-contract-v1', recorded_at=datetime.now().astimezone().isoformat(),
        runtime=runtime_rows(), client=client_windows(), local_contract=local_contract(),
        original_item_evidence=dict(path=str(previous), sha256=hashlib.sha256(previous.read_bytes()).hexdigest()),
        proposed_registration={2490231: dict(skill_id=0, individual_ms=1800000, groups=[]),
                               2490232: dict(skill_id=0, individual_ms=200, groups=[])},
        conclusion='可复用公共type2道具CD及既有本地提交契约，无需每丹独立原服抓包。尚未修改共享CD表或实现照性成功。',
        transaction_contract='锁内校验成功后取一次mono；扣丹、model、解锁及ready_at[所选cost]=mono+ms/1000写入同一draft/journal；持久化完成或恢复后才发布成功；重复请求不改deadline。',
        provenance_limit='getter/consumer证明客户端键、类型和单位；提交时点采用现有本地事务契约，不冒充恢复了原服务器0x6DC5代码或时钟。')
    OUTPUT.write_text(json.dumps(evidence, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps(dict(output=str(OUTPUT), runtime_lines={k: v['line'] for k,v in evidence['runtime']['items'].items()},
                          windows=len(evidence['client']['windows']), shared_table_modified=False), ensure_ascii=False))
