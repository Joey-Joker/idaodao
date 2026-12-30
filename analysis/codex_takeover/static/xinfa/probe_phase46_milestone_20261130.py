"""里程碑原奖励及字节协议探针；不启动目标、不修改生产或角色档。"""
import contextlib
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'static'), str(ROOT / 'static/mall')]
import current_listen_static as native
from decode_common_reward_ptt_20261112 import parse
from emulate_empty_actor import CPU, OUTPUT
from xinfa_tengxin_protocol import milestone_row


def sha(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


folder = ROOT / 'static/xinfa'
tables = json.loads((folder / 'catalog.json').read_text('utf8'))['tables']
source = tables['XinFa2MilestoneTable']['source']
with (ROOT.parent / 'server_build/out/tablebin_decomp.bin').open('rb') as stream:
    stream.seek(source['offset'])
    original_xml = stream.read(source['length'])
assert hashlib.sha256(original_xml).hexdigest() == source['sha256']
group, = [row for row in tables['XinFa2MilestoneTable']['rows'] if row['m_nMilestoneGroupID'] == '1']
reward_ids = [int(row['v']) for row in group['m_nRewardIDArray']]
reward_dir = ROOT / 'static/mall/medal_resources'
metadata = json.loads((reward_dir / 'common_reward_ptt_decoding_20261112.json').read_text('utf8'))
plain_path = reward_dir / 'common_reward_ptt_decoded_20261112.bin'
assert sha(plain_path) == metadata['plain_sha256']
with Path(metadata['source']).open('rb') as stream:
    stream.seek(metadata['sfc_offset'])
    size, = struct.unpack('<I', stream.read(4))
    compressed = stream.read(size)
assert size == metadata['compressed_size']
assert hashlib.sha256(compressed).hexdigest() == metadata['compressed_sha256']
rows, _, _ = parse(plain_path.read_bytes())
decoded = {row['m_nId']: row for row in rows if row['m_nId'] in reward_ids}
saved = {row['m_nId']: row for row in json.loads(
    (reward_dir / 'common_reward_ptt_decoded_20261112.json').read_text('utf8')) if row['m_nId'] in reward_ids}
assert decoded == saved and set(decoded) == set(reward_ids)

codecs = folder / 'phase46_milestone_codecs_20261130.txt'
with codecs.open('w', encoding='utf8') as stream, contextlib.redirect_stdout(stream):
    print('Historical-reference bytes; ordinary shell disassembly, not REA Evidence or live execution.')
    for address, size in [(0x39929b0, 0x54), (0x3992dc3, 0x3b),
                          (0x399416a, 0x23), (0x39941b2, 0x39),
                          (0x3985820, 0x142), (0x3985970, 0x12b)]:
        native.dis(address, size)

group_id = 1
request = struct.pack('>i', group_id)
cpu = CPU(request)
assert cpu.run(0x38f24d0) == (0, len(request))
assert cpu.read(OUTPUT, 4) == group_id
progress = dict(group_id=1, total_count=5, claimed=1,
                cw_pity=[dict(efficiency=2, progress=0), dict(efficiency=3, progress=5)], nx_pity=[])
response = struct.pack('>iiqq', 0, 1, 1, 1) + milestone_row(progress)
cpu = CPU(response)
assert cpu.run(0x3985820) == (0, len(response))
expected = [(0, 4, 0), (4, 4, 1), (8, 8, 1), (16, 8, 1),
            (24, 4, 1), (28, 8, 5), (36, 8, 1)]
assert all(cpu.read(OUTPUT + offset, size) == value for offset, size, value in expected)

report = dict(schema='phase46-original-milestone-investigation-v1', status='investigation_only',
    production_changed=False, new_supported_templates=0, latest_accepted_stage=45,
    source_identity={str(path): sha(path) for path in [native.DUMP_PATH, native.MAP_PATH,
        native.EXE_PATH, plain_path, reward_dir / 'common_reward_ptt_decoded_20261112.json']},
    milestone_source=source, original_group=group, reward_rows=decoded,
    original_sfc_compressed_segment_reverified=True, reward_plain_reparsed=True,
    reward_envelope_signature_verified=metadata['signature_verified'],
    request=dict(mid='0x4578', fields=[['iMilestone_group_id', 'i32']], decoder='0x38f24d0'),
    response=dict(mid='0x4579', fields=[['iRet', 'i32'], ['iMilestone_group_id', 'i32'],
        ['llClaimed_count', 'i64'], ['llTotal_claimed', 'i64'], ['stMilestone_progress', 'nested']],
        decoder='0x3985820', printer='0x3985970'),
    emulator_checks=dict(request_bytes=len(request), response_bytes=len(response),
        request_consumed_exactly=True, response_consumed_exactly=True, decoded_fields_match=True),
    disassembly=dict(path=str(codecs), sha256=sha(codecs)),
    rea_session_observed='No target open; MCP Ghidra not configured. No new full-image analysis attempted.',
    provenance='Ordinary shell inspection and existing CPU bytecode emulation of historical capture; not REA Evidence, not execution of the game, not proven current-runtime equivalence.',
    unresolved=['Original claim eligibility and meaning of total_claimed',
                'Whether a request claims all available stages or one stage',
                'Last-stage loop interval and interaction with the first four thresholds'],
    next_action='Recover original milestone calculation and claim caller before enabling reward delivery.',
    formal_saves_written=False, game_or_services_operated=False, overall_goal_status='active')
output = folder / 'phase46_milestone_original_probe_20261130.json'
output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + chr(10), encoding='utf8')
assert json.loads(output.read_text('utf8')) == json.loads(json.dumps(report))
print(json.dumps(dict(output=str(output), rewards=reward_ids, request='0x4578', response='0x4579',
    emulator_checks=report['emulator_checks'], production_changed=False), ensure_ascii=False))
