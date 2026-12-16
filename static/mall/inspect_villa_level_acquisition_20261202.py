"""精确重取等级/制造面板与7277测试绑定，保存后续获取修复依据。"""

from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from inspect_gfx_abc import abc
from dis_gfx_abc import dis
from static.mall.decode_common_reward_ptt_20261112 import path_hash
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
from static.mall.inspect_villa_owned_level_flow_20261202 import run


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REPORT = HERE/'villa_level_acquisition_contract_20261202.json'


def resource(archive, *, member=None, ordinal=None):
    path = ROOT/'SFC'/archive
    with path.open('rb') as stream:
        header = stream.read(12)
        assert header[:4] == b'SFC\x1a'
        count, = struct.unpack_from('<I', header, 8)
        index = stream.read(count*12)
        entries = list(struct.iter_unpack('<QI', index))
        if member is not None:
            ordinal, = [i for i, (key, _) in enumerate(entries) if key == path_hash(member)]
        key, offset = entries[ordinal]
        stream.seek(offset)
        size, = struct.unpack('<I', stream.read(4))
        packed = stream.read(size)
        assert len(packed) == size
    decoded = zstd.decompress(packed)
    identity = dict(archive=str(path), member=member, ordinal=ordinal, key=hex(key), offset=offset,
                    index_count=count, index_sha256=sha256(index).hexdigest(),
                    compressed_bytes=len(packed), compressed_sha256=sha256(packed).hexdigest(),
                    decoded_bytes=len(decoded), decoded_sha256=sha256(decoded).hexdigest())
    return identity, decoded


def blocks(raw):
    pos = 8+(5+4*(raw[8] >> 3)+7)//8+4
    result = []
    while pos+2 <= len(raw):
        tag, = struct.unpack_from('<H', raw, pos)
        pos += 2
        code, size = tag >> 6, tag & 63
        if size == 63:
            size, = struct.unpack_from('<I', raw, pos)
            pos += 4
        end = pos+size
        if code in (72, 82):
            start = pos if code == 72 else raw.index(0, pos+4)+1
            data = raw[start:end]
            result.append(dict(abc_offset=start, sha256=sha256(data).hexdigest(), parsed=abc(data)))
        pos = end
        if code == 0:
            break
    return result


def main():
    ui = []
    specs = [('Data/UI/MyVillaPanel.swf', (639, 799, 848, 851)),
             ('Data/UI/FurnManufacturePanel.swf', (126, 128)),
             ('Data/UI/FurnitureListPanel.swf', ())]
    for member, selected in specs:
        identity, raw = resource('UI.sfc', member=member)
        parsed = blocks(raw)
        assert len(parsed) == 1
        data = parsed[0]['parsed']
        methods = []
        for mid in selected:
            body, = [body for body in data['bodies'] if body['method'] == mid]
            methods.append(dict(id=mid, traits=data['methods'][mid]['traits'], code=body['code'],
                                code_sha256=sha256(bytes.fromhex(body['code'])).hexdigest(),
                                gfx_code_offset=parsed[0]['abc_offset']+body['offset'],
                                instructions=dis(data, mid)))
        ui.append(dict(identity=identity, abc_sha256=parsed[0]['sha256'],
                       parsed_methods=len(data['methods']), parsed_bodies=len(data['bodies']), selected_methods=methods))
    manufacture = ui[1]['selected_methods'][0]
    assert 'CreateBuildingEntityReq' in manufacture['instructions']
    assert '::isBindCb' in manufacture['instructions'] and '::numberStepper' in manufacture['instructions']
    overview = {row['id']: row for row in ui[0]['selected_methods']}
    assert '::visible' in overview[639]['instructions']
    assert [line for line in overview[799]['instructions'].splitlines() if 'call' in line] == []
    assert 'activedEntities' in overview[851]['instructions']
    lua_identity, lua = resource('Common.sfc', ordinal=18603)
    text = lua.decode('utf-8-sig').splitlines()
    snippets = []
    for start, end in ((13, 20), (1362, 1364)):
        snippets.append(dict(first_line=start, last_line=end, source='\n'.join(text[start-1:end])))
    assert 'qs.CheckActorVillaLevel' in snippets[0]['source']
    assert 'qs.GetActorVillaLevel' in snippets[0]['source']
    assert 'qs.LuaVWhIsUnlock' in snippets[1]['source']

    registry = native.PE.get_data(0x5330190-native.IB, 16)
    name, function = struct.unpack('<QQ', registry)
    label = native.PE.get_data(name-native.IB, 80).split(b'\0', 1)[0].decode('ascii')
    assert (label, function) == ('TestUnlockBlueprint', 0x22401D0)
    cpu = CPU(b'')
    selected = OUTPUT+0x30000
    cpu.write(selected, 1, 4)
    cpu.write(selected+4, 815, 4)
    cpu.put('rbx', selected)
    captured = {}
    def send_boundary():
        body = cpu.get('r8')
        count = cpu.read(body+4, 4)
        captured.update(mid=hex(cpu.get('edx')), native_struct_bytes=cpu.get('r9d'),
                        first_field=cpu.read(body, 4), count=count,
                        first_array=[cpu.read(body+8+i*4, 4) for i in range(count)],
                        second_array=[cpu.read(body+0x3E88+i*4, 4) for i in range(count)])
    run(cpu, 0x367E084, stop=0x367E0C0, fixtures={0x367E0BB: send_boundary})
    assert captured == dict(mid='0x7277', native_struct_bytes=0x7D08, first_field=3, count=1,
                            first_array=[815], second_array=[1])
    functions = [function_evidence(at) for at in (0x22401D0, 0x367E000, 0x2E274E0, 0x2E280E0)]
    packing = window(0x367E084, 0x367E0C0)
    references = []
    for name in ('villa_level_acquisition_resource_hits_20261202.json', 'villa_level_acquisition_ui_hits_20261202.json',
                 'villa_owned_level_flow_contract_20261202.json', 'villa_level_craft_repair_20261202.json'):
        path = HERE/name
        references.append(dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest()))
    report = dict(schema='villa-level-acquisition-contract-v1', as_of='2026-12-02', goal_status='active',
        resources=ui, lua_wrapper=dict(identity=lua_identity, snippets=snippets),
        current_pe_test_binding=dict(address='0x5330190', bytes=registry.hex(), sha256=sha256(registry).hexdigest(),
                                     name=label, wrapper=hex(function)),
        historical_functions=functions, historical_packing_window=packing, native_packing_probe=captured,
        search_and_previous_evidence=references,
        findings=[
            'The original manufacture confirmation passes entityId, integer amount and selected material-binding checkbox to CreateBuildingEntityReq.',
            'MyVillaPanel.onUpgradeClick toggles its preview panel; UpgradeUnlockCard.handleCardClick has no action calls.',
            'The upgrade preview receives activedEntities as data; those methods do not establish the server moment that grants warehouse unlocks.',
            'The located 7277 sender is reached from the Lua binding named TestUnlockBlueprint and packs first_field=3 with two one-element arrays.',
            '72CF callback 0x2e280e0 forwards successful own-land data to 0x30b5760; the separate flow contract proves the client level field and empty-level zero.',
            '72C0 callback 0x2e274e0 forwards the warehouse body to BuildingEntityStorageData at 0x2747ce0.'
        ],
        limitations=[
            'The constant-MID sender search is bounded to direct mov-immediate forms and does not prove there are no other 7277 callers.',
            'A debug binding name and its packing probe do not prove the complete public request contract or meanings of all first-field values.',
            'Current PE bindings and historical code are distinct evidence; no live process or official service was used.',
            'Original server unlock timing, absent iUnlockInfo defaults, level-up acquisition and supplies progression remain unresolved; no mass grant is made.'
        ],
        next_action='Trace the warehouse unlocked/locked record builders and original 7278 unlock receiver, and source the actual level/supplies acquisition rules before changing persistent entitlements.',
        producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        scope=dict(production_changed=False, game_started=False, official_services_contacted=False, production_role_saves_modified=False))
    REPORT.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+'\n').encode('utf-8'))
    print(json.dumps(dict(path=str(REPORT), sha256=sha256(REPORT.read_bytes()).hexdigest(),
                         ui_members=len(ui), lua_members=1, native_packing_probe=captured), ensure_ascii=False))


if __name__ == '__main__':
    main()
