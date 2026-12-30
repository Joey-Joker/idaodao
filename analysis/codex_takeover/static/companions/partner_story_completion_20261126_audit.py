"""复核本轮保留的源字节及旧交付，生成独立清单。"""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / 'partner_story_completion_20261126'
BUSINESS = HERE.parents[1]
ROOT = BUSINESS.parents[1]


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def identity(path):
    return dict(path=str(path), size=path.stat().st_size, sha256=sha(path.read_bytes()))


def main():
    ranges = []
    partial = []
    def visit(value, document):
        if isinstance(value, list):
            for row in value:
                visit(row, document)
        elif isinstance(value, dict):
            if isinstance(value.get('source'), dict) and isinstance(value.get('bytes'), str) and 'sha256' in value:
                source = value['source']
                length = len(bytes.fromhex(value['bytes']))
                assert value.get('length', value.get('size', length)) == length
                with Path(source['path']).open('rb') as handle:
                    handle.seek(source['offset'])
                    raw = handle.read(length)
                assert raw.hex() == value['bytes'] and sha(raw) == value['sha256'], document
                ranges.append(dict(document=document, source=source, size=length, sha256=sha(raw)))
                if 'decoded_bytes' in value and value['decoded_bytes'] != length:
                    partial.append(dict(document=document, va=hex(source['va']), requested=length, decoded=value['decoded_bytes'],
                                        meaning='raw range verified; partial/misaligned instruction window, not a complete-function claim'))
            for row in value.values():
                if isinstance(row, (list, dict)):
                    visit(row, document)

    for path in sorted(OUT.glob('*.json')):
        if path.name not in ('manifest.json', 'source_range_audit.json'):
            visit(json.loads(path.read_text(encoding='utf8')), path.name)
    instructions = json.loads((OUT / 'codec_interpreted_instructions.json').read_text(encoding='utf8'))
    assert instructions['instruction_count'] == len(instructions['instructions'])
    verification = json.loads((OUT / 'verification.json').read_text(encoding='utf8'))
    assert len(verification['cases']) == verification['case_count'] == 96
    assert sum(case['result'] == 0 for case in verification['cases']) == 65
    old_path = HERE / 'partner_native_bridge_20261126/manifest_native_bridge_20261126.json'
    old = json.loads(old_path.read_text(encoding='utf8'))
    for row in old['files']:
        assert identity(Path(row['path'])) == row, row['path']
    audit = dict(source_ranges_checked=len(ranges), ranges=ranges, partial_disassembly_windows=partial,
                 previous_delivery_manifest=identity(old_path), previous_delivery_files_unchanged=len(old['files']))
    (OUT / 'source_range_audit.json').write_text(json.dumps(audit, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    dependencies = [
        HERE / 'trace_partner_native_bridge_20261126.py', HERE / 'verify_partner_native_bridge_20261126.py',
        HERE.parent / 'mall/emulate_empty_actor.py', HERE.parent / 'current_listen_static.py',
        HERE.parent / 'skills/native_names.py', HERE.parent / 'dungeons/extract_single_longshoushan.py',
        BUSINESS / 'quest_protocol.py', BUSINESS / 'native_items.py', BUSINESS / 'skill_protocol.py',
        HERE / 'partner_promotion_display_resource_evidence_20261125.json',
        HERE / 'partner_promotion_event_sources_20261126/evidence.json',
        HERE.parent / 'dungeons/event_chain/common_logic/index.json', old_path]
    files = [p for p in sorted(OUT.rglob('*')) if p.is_file() and p.name != 'manifest.json']
    files += sorted(HERE.glob('partner_story_completion_20261126*.py'))
    carriers = [ROOT / 'analysis/protect/out/client_text_nr2.bin', ROOT / 'analysis/protect/out/client_text_nr2.map.json',
                ROOT / 'XVersion/WuXia_Client_dx12.exe']
    manifest = dict(scope='Only new partner_story_completion_20261126 directory and prefixed tools; excludes own manifest hash',
                    method='saved historical text plus current PE data, original source/frame hash verification; no target execution or REA Evidence ID',
                    files=[identity(p) for p in files], read_only_dependencies=[identity(p) for p in dependencies],
                    source_carriers=[identity(p) for p in carriers],
                    large_resource_carriers=[dict(path=str(ROOT / 'analysis/server_build/out/tablebin_decomp.bin'), size=(ROOT / 'analysis/server_build/out/tablebin_decomp.bin').stat().st_size,
                                                 identity_scope='six exact ranges checked in verified_original_resource_rows.json, not whole-carrier hash'),
                                            dict(path=str(ROOT / 'SFC/Common.sfc'), size=(ROOT / 'SFC/Common.sfc').stat().st_size,
                                                 identity_scope='eight exact compressed frames and decompressed content checked; not whole-carrier hash')],
                    audit=dict(source_range_checks=len(ranges), partial_windows=len(partial), previous_delivery_files_unchanged=len(old['files'])))
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf8')
    print(f'PASS: {len(ranges)} source ranges, {len(instructions["instructions"])} interpreted instructions, {len(files)} new delivery files, {len(old["files"])} previous delivery files unchanged; {len(partial)} explicitly partial disassembly windows.')


if __name__ == '__main__':
    main()
