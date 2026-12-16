"""只读比对已点名输入；仅生成本前缀归因证据，不导入生产模块。"""
from datetime import datetime
import difflib
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PREFIX = Path(__file__).with_suffix('')
CHECKPOINT = '../mall_purchase_repair_nine_agents_20261127/phase10_start_checkpoint.json'
PARENT = '../mall_purchase_repair_nine_agents_20261127/'
MALL = 'static/mall/'
evidence = {}


def read(name):
    data = (ROOT / name).read_bytes()
    evidence[name] = hashlib.sha256(data).hexdigest()
    return data


def digest(data):
    return hashlib.sha256(data).hexdigest()


def normal(mapping):
    return {name.replace('\\', '/'): value for name, value in mapping.items()}


def hashes(names):
    return {name: digest((ROOT / name).read_bytes()) for name in sorted(names)}


def difference(before, after, old_name, new_name):
    return '\n'.join(difflib.unified_diff(
        before.decode('utf-8-sig').splitlines(), after.decode('utf-8-sig').splitlines(),
        fromfile=old_name, tofile=new_name, lineterm='')) + '\n'


started = datetime.now().astimezone().isoformat()
read(Path(__file__).resolve().relative_to(ROOT).as_posix())
checkpoint = json.loads(read(CHECKPOINT))
baseline = json.loads(read(checkpoint['base_report']))
initial = normal(checkpoint['source_hashes'])
historical = normal(baseline['source_hashes'])
before_hashes = hashes(initial)
preexisting = sorted(name for name in historical if initial[name] != historical[name])
assert preexisting == sorted(checkpoint['preexisting_changed_sources'])
added = sorted(initial.keys() - historical.keys())
changed = sorted(name for name in initial if before_hashes[name] != initial[name])

conditions = json.loads(read(MALL + 'phase10_conditions_20261127.json'))
gifts = json.loads(read(MALL + 'phase10_gifts_20261127_summary.json'))
house = json.loads(read(MALL + 'phase10_house_20261127_report.json'))
transfer = json.loads(read(MALL + 'phase10_career_transfer_20261127.json'))
vip = json.loads(read(MALL + 'phase10_vip_observer_20261127.verification.json'))
qizhen = json.loads(read(MALL + 'phase10_qizhen_20261127_result.json'))
qizhen_delta = json.loads(read(MALL + 'phase10_qizhen_20261127_delta.json'))
hair = json.loads(read(MALL + 'phase10_hair_activity_20261127.inputs.before.json'))
read(MALL + 'phase10_gift_review_hair_20261127.md')
parent_progress = read(PARENT + 'PROGRESS.md').decode('utf-8-sig')
parent_runner = read(PARENT + 'phase10_joint_runner.py').decode('utf-8-sig')
assert 'additional_modules=modules, additional_sources=sorted(inputs)' in parent_runner
assert 'child_source_sha256=child_hash' in parent_runner

specs = [
    ('conditions', 'mall_purchase_conditions.py', 'phase10_conditions_20261127.before.py',
     '53c46bb9442b2d5c1cbbb4a44d9eeb3a348c0f76f236d1ea32c6af76a58543ac',
     'phase10_conditions_20261127.diff', '条件空白归一化和等级返回正则限定ASCII'),
    ('gifts', 'native_gifts.py', 'phase10_gifts_20261127_native_gifts.before.py',
     gifts['production_after_sha256'], None, '回执重放补同步步步、极乐花及时效外观'),
    ('house', 'housing_legacy_protocol.py', 'phase10_house_20261127_housing_legacy_protocol.py.before',
     house['production_after_sha256'], None, '家园操作的wall_clock采样移入原事务锁'),
    ('transfer', 'career_transfer_store.py', 'phase10_career_transfer_20261127_store.before.py',
     transfer['after']['career_transfer_store.py'], 'phase10_career_transfer_20261127.patch',
     '按真实回转方向校验对应丹药'),
    ('hair', 'native_hair_palette.py', 'phase10_hair_activity_20261127.before.py',
     '7268f046309c5dfa78e64d9753776bba5a615ee730a148c676886aa8c98207cf',
     None, '分解提交后的_restore移出业务拒绝except边界'),
    ('vip', 'static/learning/status_vip_observer_20261127.js', 'phase10_vip_observer_20261127.source.before.js',
     vip['observer_sha256'], 'phase10_vip_observer_20261127.diff',
     '观察失败撤销旧证明及尚未完成的candidate'),
    ('qizhen', 'native_fitting_lottery.py', 'phase10_qizhen_20261127_native_fitting_lottery.before.py',
     qizhen_delta['production_sha256'], 'phase10_qizhen_20261127_production.diff',
     '累计领奖重放恢复后核验当前领取状态'),
]
rows, diffs = [], []
wallet_before_name = MALL + 'phase10_qizhen_20261127_walletfix_native_fitting_lottery.before.py'
wallet_before = read(wallet_before_name)
assert digest(wallet_before) == qizhen_delta['production_sha256']

for domain, name, backup, expected_after, patch, purpose in specs:
    backup_name = MALL + backup
    original, current = read(backup_name), read(name)
    # 奇珍第一处与随后钱包补发分层，不把已授权第二处混进第一处diff。
    endpoint = wallet_before if domain == 'qizhen' else current
    text_diff = difference(original, endpoint, backup_name, name)
    supplied_match = None
    if patch:
        supplied = read(MALL + patch).decode('utf-8-sig')
        supplied_match = supplied.splitlines()[2:] == text_diff.splitlines()[2:]
    baseline_match = digest(original) == initial[name] if name in initial else None
    row = dict(domain=domain, path=name, classification='authorized_phase10_production_patch',
               checkpoint_covered=name in initial, before_path=backup_name,
               before_sha256=digest(original), before_matches_checkpoint=baseline_match,
               attributed_after_sha256=digest(endpoint), expected_after_sha256=expected_after,
               current_sha256=digest(current), exact_expected_after=digest(endpoint) == expected_after,
               supplied_diff_path=MALL + patch if patch else None, supplied_diff_hunks_match=supplied_match,
               purpose=purpose, diff=text_diff)
    rows.append(row)
    diffs.append(text_diff)

assert digest(read(MALL + 'phase10_gifts_20261127_native_gifts.before.py')) == gifts['production_before_sha256']
assert digest(read(MALL + 'phase10_house_20261127_housing_legacy_protocol.py.before')) == house['production_before_sha256']
assert digest(read(MALL + 'phase10_career_transfer_20261127_store.before.py')) == transfer['original_store_sha256']
assert digest(read(MALL + 'phase10_hair_activity_20261127.before.py')) == next(
    row['sha256'] for row in hair['sources'] if row['path'] == 'native_hair_palette.py')
assert vip['production_write_set'] == ['static/learning/status_vip_observer_20261127.js']
assert vip['existing_test_write_set'] == ['static/learning/test_status_vip_observer_20261127.js']
assert conditions['production_changes'] == ['mall_purchase_conditions.py']
assert qizhen['production_write_set'] == ['native_fitting_lottery.py']

# 两份共享测试入口没有本轮完整before拷贝；反向还原明确改动并命中起点原字节哈希。
test_name = 'static/learning/test_status_vip_observer_20261127.js'
current_test = read(test_name)
newline = b'\r\n' if b'\r\n' in current_test else b'\n'
new = (b"f.vip();f.clock(o);unknown(f,['skipDone','wrong_done_thread'].includes(mode)?" + newline +
       b"   'primary_clock_observation_required':'VIP_and_clock_observation_required');")
old = b"f.vip();f.clock(o);unknown(f,'primary_clock_observation_required');"
assert current_test.count(new) == 1
old_test = current_test.replace(new, old).replace(
    b"f.clock({afterTime:()=>f.u(f.clockPacket,0x1111)});unknown(f,'VIP_and_clock_observation_required');",
    b"f.clock({afterTime:()=>f.u(f.clockPacket,0x1111)});unknown(f,'primary_clock_observation_required');")
assert digest(old_test) == initial[test_name]
assert digest(current_test) == vip['test_hashes'][test_name]

verify_name = 'verify_mall_purchase_repair_20261126.py'
current_verify = read(verify_name)
newline = b'\r\n' if b'\r\n' in current_verify else b'\n'
signature = (b"def main(destination=None, *, child_source_sha256='c558dad0f444546a24d0d261deaf5514edec1c56e8944e1695856748acb8e6f0'," +
             newline + b"         additional_modules=(), additional_sources=()):")
assert current_verify.count(signature) == 1
old_verify = current_verify.replace(signature, b'def main(destination=None):')
old_verify = old_verify.replace(b'    names.extend(additional_sources)' + newline, b'')
old_verify = old_verify.replace(
    b'    names.extend(Path(module.__file__).resolve().relative_to(ROOT).as_posix() for module in additional_modules)' + newline, b'')
old_verify = old_verify.replace(
    b'vip_checkout_tests, vip_boundary_tests, vip_observer_tests) + tuple(additional_modules)',
    b'vip_checkout_tests, vip_boundary_tests, vip_observer_tests)')
old_verify = old_verify.replace(b'            child_source_sha256):',
    b"            'c558dad0f444546a24d0d261deaf5514edec1c56e8944e1695856748acb8e6f0'):")
assert digest(old_verify) == initial[verify_name]

for name, original, current, purpose in [
    (test_name, old_test, current_test, 'VIP原127场景同步两处失败校时reason预期'),
    (verify_name, old_verify, current_verify, '父集成参数化child哈希及附加测试模块/监测输入'),
]:
    text_diff = difference(original, current, 'checkpoint-hash-reconstructed/' + name, name)
    rows.append(dict(path=name, classification='authorized_phase10_test_or_parent_integration',
                     checkpoint_covered=True, before_sha256=digest(original),
                     before_matches_checkpoint=True, current_sha256=digest(current),
                     purpose=purpose, reconstruction='reverse_enumerated_changes_exact_checkpoint_sha256',
                     diff=text_diff))
    diffs.append(text_diff)

wallet_current = read('native_fitting_lottery.py')
wallet_diff = difference(wallet_before, wallet_current, wallet_before_name, 'native_fitting_lottery.py')
newline = b'\r\n' if b'\r\n' in wallet_before else b'\n'
old = b'                    return [*self.mall.snapshot_packets(),previous,*self.shop.condition_updates(),self.initial()]'
new = (b'                    packets=self.mall.snapshot_packets()' + newline +
       b'                    if mid==REWARD_REQ:packets.extend((self.mall.account(),self.mall.money()))' + newline +
       b'                    return [*packets,previous,*self.shop.condition_updates(),self.initial()]')
assert wallet_before.count(old) == 1
wallet_expected = wallet_before.replace(old, new)
wallet_exact = wallet_current == wallet_expected
wallet = dict(status='authorized_exact_wallet_followup' if wallet_exact else
              'not_yet_applied_at_review_snapshot' if wallet_current == wallet_before else
              'changed_after_first_patch_pending_final_wallet_evidence',
              before_path=wallet_before_name, before_sha256=digest(wallet_before),
              current_sha256=digest(wallet_current), diff=wallet_diff,
              exact_expected_delta=wallet_exact, expected_after_sha256=digest(wallet_expected),
              first_patch_to_wallet_before_chain_verified=digest(wallet_before) == qizhen_delta['production_sha256'],
              purpose='累计领奖回执重放补发当前account和money；未增加抽取回放的钱包包',
              authorization_evidence=PARENT + 'PROGRESS.md',
              authorization_present='钱包' in parent_progress and '奇珍智能体' in parent_progress)
if wallet_current != wallet_before:
    diffs.append(wallet_diff)

milestone_name = 'static/test_qizhen_milestone_consumer_20261126.py'
milestone_before_name = MALL + 'phase10_qizhen_20261127_walletfix_milestone_test.before.py'
milestone_before, milestone_current = read(milestone_before_name), read(milestone_name)
newline = b'\r\n' if b'\r\n' in milestone_before else b'\n'
helper = newline.join([
    b'    def assert_replay(self, replies, original):',
    b'        self.assertEqual([p for p in replies if roles.op(p) in (0x3a68, 0x6cd)],',
    b'                         [self.mall.account(), self.mall.money()])',
    b'        self.assertEqual([p for p in replies if roles.op(p) not in (0x3a68, 0x6cd)], original)',
    b'', b'',
])
assert milestone_before.count(b'    def cold(self):') == 1
milestone_expected = milestone_before.replace(b'    def cold(self):', helper + b'    def cold(self):')
milestone_expected = milestone_expected.replace(
    b'self.assertEqual(self.call()[0], replies)', b'self.assert_replay(self.call()[0], replies)').replace(
    b'self.assertEqual(self.call(82)[0], replies)', b'self.assert_replay(self.call(82)[0], replies)')
milestone_exact = milestone_current == milestone_expected
milestone_diff = difference(milestone_before, milestone_current, milestone_before_name, milestone_name)
rows.append(dict(path=milestone_name, classification='authorized_phase10_wallet_compatibility_test' if milestone_exact
                 else 'pending_delta_evidence', checkpoint_covered=True,
                 before_path=milestone_before_name, before_sha256=digest(milestone_before),
                 before_matches_checkpoint=digest(milestone_before) == initial[milestone_name],
                 current_sha256=digest(milestone_current), exact_expected_after=milestone_exact,
                 purpose='既有累计领取测试分开校验新增当前钱包回包与原回包', diff=milestone_diff))
diffs.append(milestone_diff)

attributed = {row['path'] for row in rows if row.get('before_matches_checkpoint')
              and row.get('exact_expected_after', True)}
unattributed = sorted(set(changed) - attributed)
residual = [dict(path=row['path'], reason='current_bytes_differ_from_attributed_after',
                 attributed_after_sha256=row['attributed_after_sha256'], current_sha256=row['current_sha256'])
            for row in rows if 'attributed_after_sha256' in row
            and row['current_sha256'] != row['attributed_after_sha256']
            and not (row['path'] == 'native_fitting_lottery.py' and wallet_exact and wallet['authorization_present'])]
after_hashes = hashes(initial)
source_changes_during_review = sorted(name for name in initial if after_hashes[name] != before_hashes[name])
evidence_after = hashes(evidence)
evidence_changes = sorted(name for name in evidence if evidence_after[name] != evidence[name])
checks = dict(
    checkpoint_count_is_100=len(initial) == 100, historical_count_is_95=len(historical) == 95,
    preexisting_count_is_12=len(preexisting) == 12,
    all_preexisting_still_at_checkpoint=all(before_hashes[name] == initial[name] for name in preexisting),
    all_production_before_copies_match_checkpoint=all(
        row['before_matches_checkpoint'] for row in rows[:7] if row['checkpoint_covered']),
    all_declared_first_patch_after_hashes_match=all(row['exact_expected_after'] for row in rows[:7]),
    all_supplied_diff_hunks_match=all(
        row['supplied_diff_hunks_match'] for row in rows[:7] if row['supplied_diff_path']),
    vip_test_reconstruction_matches_checkpoint=digest(old_test) == initial[test_name],
    parent_verifier_reconstruction_matches_checkpoint=digest(old_verify) == initial[verify_name],
    wallet_exact_delta_and_authorization=wallet_exact and wallet['authorization_present'],
    milestone_before_matches_checkpoint=digest(milestone_before) == initial[milestone_name],
    milestone_exact_wallet_assertion_delta=milestone_exact,
    stable_checkpoint_inputs=not source_changes_during_review, stable_evidence_inputs=not evidence_changes,
)
document = dict(
    schema='phase10-dual-readonly-source-identity-v1', started_at=started,
    finished_at=datetime.now().astimezone().isoformat(), checkpoint_path=CHECKPOINT,
    checkpoint_recorded_at=checkpoint['recorded_at'], historical_report=checkpoint['base_report'],
    historical_input_count=len(historical), checkpoint_input_count=len(initial),
    checkpoint_added_inputs=added, preexisting_changes=preexisting,
    preexisting_save_change_declared_only=checkpoint['preexisting_changed_saves'],
    checkpoint_new_changed_count=len(changed), checkpoint_new_changed=changed,
    checkpoint_unchanged_count=len(initial) - len(changed),
    initial_production_patch_count=7, initial_production_paths=sorted(row['path'] for row in rows[:7]),
    current_production_patch_count=8 if wallet_exact else 7,
    checkpoint_uncovered_production_paths=sorted(row['path'] for row in rows[:7] if not row['checkpoint_covered']),
    attribution=rows, wallet_followup=wallet, unattributed_checkpoint_paths=unattributed,
    residual_current_deltas=residual, checks=checks,
    source_hashes_before=before_hashes, source_hashes_after=after_hashes,
    source_changes_during_review=source_changes_during_review, evidence_sha256=evidence,
    evidence_changes_during_review=evidence_changes,
    actual_command="E:/Python315/python.exe -B -X utf8 static/mall/phase10_dual_review_source_identity_20261127.py",
    no_test_suite_executed=True, no_production_module_imported=True,
    scope='100 named checkpoint inputs, seven named production before/diff chains, VIP test and parent verifier; no repository scan',
    limitations=[
        '宅邸和染发不在起点100项内，只能确认独占before到当前的补丁身份，不能倒推22:45全部源码身份。',
        '本轮7处生产修复与checkpoint内7个变化文件是不同计数；钱包是同一奇珍文件的第8处修复。',
        '原12项变化均在checkpoint前，不归为本轮写集；未读取当前正式角色档，不声明与历史档一致。',
        '本报告不是phase9历史282项或本轮联合测试通过证明，不覆盖未点名源码。',
    ])
PREFIX.with_suffix('.json').write_text(json.dumps(document, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
Path(str(PREFIX) + '.diff').write_text('\n'.join(diffs), encoding='utf-8')
print(json.dumps(dict(checkpoint_inputs=len(initial), changed=changed, preexisting=len(preexisting),
                     checks=checks, unattributed=unattributed, residual=residual, wallet=wallet['status'],
                     report=str(PREFIX.with_suffix('.json'))), ensure_ascii=False, indent=2))
