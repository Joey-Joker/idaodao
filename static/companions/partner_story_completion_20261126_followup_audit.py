"""复核新增补充证据；不锁定或比较主会话生产文件。"""
import hashlib
import json
import struct
import sys
from pathlib import Path
from compression import zstd

HERE = Path(__file__).resolve().parent
OUT = HERE / 'partner_story_completion_20261126_followup'
PREVIOUS = HERE / 'partner_story_completion_20261126'
BUSINESS = HERE.parents[1]
ROOT = BUSINESS.parents[1]
sys.path.insert(0, str(HERE.parent / 'dungeons'))
from extract_single_longshoushan import xml as parse_original_xml


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(path):
    return dict(path=str(path), size=path.stat().st_size, sha256=sha(path.read_bytes()))


def main():
    ranges, partial = [], []
    carriers = [ROOT / 'analysis/protect/out/client_text_nr2.bin',
                ROOT / 'analysis/protect/out/client_text_nr2.map.json',
                ROOT / 'XVersion/WuXia_Client_dx12.exe']
    allowed_sources = {str(path.resolve()).casefold() for path in carriers}

    def visit(value, document):
        if isinstance(value, list):
            for row in value:
                visit(row, document)
        elif isinstance(value, dict):
            if isinstance(value.get('source'), dict) and isinstance(value.get('bytes'), str):
                source, expected = value['source'], bytes.fromhex(value['bytes'])
                path = Path(source['path'])
                assert str(path.resolve()).casefold() in allowed_sources, path
                assert value.get('length', value.get('size', len(expected))) == len(expected), document
                with path.open('rb') as handle:
                    handle.seek(source['offset'])
                    raw = handle.read(len(expected))
                assert raw == expected, (document, source)
                if 'sha256' in value:
                    assert sha(raw) == value['sha256'], (document, source)
                ranges.append(dict(document=document, source=source, size=len(raw), sha256=sha(raw)))
                if 'decoded_bytes' in value and value['decoded_bytes'] != len(raw):
                    partial.append(dict(document=document, va=hex(source['va']), requested=len(raw),
                                        decoded=value['decoded_bytes']))
            for row in value.values():
                if isinstance(row, (list, dict)):
                    visit(row, document)

    for path in sorted(OUT.glob('*.json')):
        if path.name not in ('source_range_audit.json', 'manifest.json'):
            visit(json.loads(path.read_text(encoding='utf8')), path.name)

    instructions = json.loads((OUT / 'interpreted_instructions.json').read_text(encoding='utf8'))['instructions']
    assert len(instructions) == 430 and len({row['va'] for row in instructions}) == 430
    verification = json.loads((OUT / 'verification.json').read_text(encoding='utf8'))
    counts = {key: len(verification[key]) for key in ('factory_cases', 'counter_cases', 'qmi_codec_cases',
              'state_gate_cases', 'repeated_cases', 'display_module_cases', 'display_template_cases')}
    assert list(counts.values()) == [18, 30, 12, 11, 4, 9, 4]
    assert sum(counts.values()) == verification['case_count'] == 88
    assert verification['enum']['value'] == 23
    assert verification['enum']['remap']['bytes'] == '0c'
    assert verification['enum']['target']['bytes'] == 'ae410502'
    assert verification['enum']['target']['va'] == '0x24541ae'

    complete = []
    critical = {}
    for name, index, start, end in (
            ('counter_factory_complete_code.json', 0, 0x2453e10, 0x24560a2),
            ('enum_and_counter_exact.json', 1, 0x2440140, 0x24403be),
            ('reward_open_complete.json', 0, 0x2a13510, 0x2a141e9)):
        row = json.loads((OUT / name).read_text(encoding='utf8'))[index]
        assert row['source']['va'] == start and row['length'] == end - start + 1
        assert row['decoded_bytes'] == row['length']
        at = start
        for ins in row['instructions']:
            assert ins['va'] == at, (name, hex(at))
            at += len(bytes.fromhex(ins['bytes']))
            critical[ins['va']] = ins
        assert at == end + 1 and row['instructions'][-1]['va'] == end
        assert row['instructions'][-1]['mnemonic'] == 'ret'
        complete.append(dict(document=name, index=index, start=hex(start), inclusive_ret=hex(end),
                             size=row['length'], sha256=row['sha256'],
                             meaning='contiguous retained function bytes; not all branches executed'))
    assert critical[0x2454164]['bytes'] == '41b901000000'
    assert critical[0x244036a]['bytes'] == '44896104'
    assert critical[0x2456055]['operands'] == '0x2440140'

    previous_integrity = []
    for path in (PREVIOUS / 'manifest.json', HERE / 'partner_native_bridge_20261126/manifest_native_bridge_20261126.json'):
        manifest = json.loads(path.read_text(encoding='utf8'))
        for row in manifest['files']:
            file = Path(row['path'])
            # 仅历史独立交付files；不读取其read_only_dependencies或生产文件来判不变。
            assert file.is_relative_to(PREVIOUS) or file.is_relative_to(HERE / 'partner_native_bridge_20261126') or (
                file.parent == HERE and file.name in {
                    'partner_story_completion_20261126_audit.py', 'partner_story_completion_20261126_trace.py',
                    'partner_story_completion_20261126_verify.py', 'trace_partner_native_bridge_20261126.py',
                    'verify_partner_native_bridge_20261126.py'}), file
            assert identity(file) == row, file
        previous_integrity.append(dict(manifest=identity(path), unchanged_delivery_files=len(manifest['files'])))
    assert [row['unchanged_delivery_files'] for row in previous_integrity] == [83, 124]

    previous_manifest = json.loads((PREVIOUS / 'manifest.json').read_text(encoding='utf8'))
    carrier_identities = [identity(path) for path in carriers]
    assert carrier_identities == previous_manifest['source_carriers']
    quests = json.loads((PREVIOUS / 'verified_original_resource_rows.json').read_text(encoding='utf8'))['quests']
    binding_proofs = []
    for row in quests:
        source = row['source']
        with Path(source['path']).open('rb') as handle:
            handle.seek(source['offset'])
            raw = handle.read(source['size'])
        assert sha(raw) == source['sha256']
        tree = parse_original_xml(raw)
        nodes = [node for node in tree.iter() if node.attrib.get('dwQuestID') == str(row['quest_id'])]
        assert len(nodes) == 1
        requests = [node for node in nodes[0].iter('request') if 'enumGoal' in node.attrib]
        assert len(requests) == 1 and requests[0].attrib == row['original_request']
        request = requests[0].attrib
        assert request['enumGoal'] == 'QRT_COMPLETE_EVENT' and request['requestIndex'] == '0'
        assert int(request['dwGoalParam1']) == row['event_id'] and int(request['nGoalParam2']) == row['plane_id']
        cases = [case for case in verification['factory_cases'] if case['partner'] == row['partner_id']]
        assert len(cases) == 3 and {case['snapshot_fixture'] for case in cases} == {0, 1, 2}
        assert all(case['threshold'] == 1 and case['quest'] == row['quest_id'] and case['event'] == row['event_id']
                   and case['plane'] == row['plane_id'] and '0x2454164' in case['path'] for case in cases)
        binding_proofs.append(dict(partner=row['partner_id'], quest=row['quest_id'], event=row['event_id'],
                                   plane=row['plane_id'], request_index=0, enum=23, threshold=1, source=source))
    conclusions = json.loads((OUT / 'conclusions.json').read_text(encoding='utf8'))
    assert conclusions['bindings'] == [dict(partner=r['partner'], quest=r['quest'], event=r['event'],
                                           plane=r['plane'], index=0, threshold=1) for r in binding_proofs]

    lua = json.loads((OUT / 'verified_quest_lua.json').read_text(encoding='utf8'))
    with (ROOT / 'SFC/Common.sfc').open('rb') as handle:
        handle.seek(lua['frame'] - 4)
        compressed_size = struct.unpack('<I', handle.read(4))[0]
        compressed = handle.read(compressed_size)
    original = zstd.ZstdDecompressor().decompress(compressed, max_length=16*1024*1024)
    assert sha(compressed) == lua['compressed_sha256']
    assert original == Path(lua['path']).read_bytes() and sha(original) == lua['sha256']
    audit = dict(source_ranges_checked=len(ranges), ranges=ranges, focused_cases=counts,
                 interpreted_instruction_count=len(instructions), complete_retained_ranges=complete,
                 original_quest_bindings=binding_proofs, original_quest_lua=lua,
                 previous_integrity=previous_integrity, partial_disassembly_windows=partial,
                 known_excluded_windows=[
                     dict(document='goal_enum_and_lua_update.json', va='0x1ac2e30', reason='misaligned start; one decoded byte'),
                     dict(document='reward_open_complete.json', va='0x2a11a60', reason='start inside preceding call immediate'),
                     dict(document='lua_counter_update_and_reward_end.json', va='0x2a13f60', reason='misaligned start; use complete 0x2a13510 instead'),
                     dict(document='quest_request_counter_factory.json', va='0x2453e10', reason='oversized window includes tables/following data; use exact 0x2293 function')],
                 production_files_hashed_or_locked=False,
                 authorized_main_session_change='snapshot material count projection to int(material_count>=3); not agent drift',
                 boundary='byte identity does not prove aligned code, all branches, complete indirect graph or server execution')
    (OUT / 'source_range_audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    files = [path for path in sorted(OUT.rglob('*')) if path.is_file() and path.name != 'manifest.json']
    files += sorted(HERE.glob('partner_story_completion_20261126_followup*.py'))
    manifest = dict(scope='new followup directory and followup-prefixed tools only; excludes manifest self hash',
                    method='retained historical text plus current PE data; Python-only interpretation; no native execution or REA provider Evidence ID',
                    files=[identity(path) for path in files], source_carriers=carrier_identities,
                    prior_delivery_manifests=[row['manifest'] for row in previous_integrity],
                    production_files_hashed_or_locked=False,
                    audit=dict(source_ranges=len(ranges), interpreted_instructions=len(instructions), focused_cases=88,
                               original_quest_rows=6, previous_story_files_unchanged=83, previous_native_files_unchanged=124))
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    message = (f'PASS: {len(ranges)} source ranges; 430 interpreted instructions; six reparsed original quest bindings; '
               f'88 recorded focused cases; 83+124 previous delivery files unchanged; {len(files)} new delivery files; '
               'production files not hashed or locked.')
    print(message)


if __name__ == '__main__':
    main()
