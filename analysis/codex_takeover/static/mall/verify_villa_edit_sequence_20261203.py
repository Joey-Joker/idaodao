"""同进程事务回归、保留实机可比动作与来源稳定性检查。"""
from hashlib import sha256
import io
import json
from pathlib import Path
import struct
from time import perf_counter
import unittest


HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
REPORT = HERE/'villa_edit_sequence_transaction_20261203.json'
LOG = HERE/'villa_edit_sequence_transaction_20261203.log'
MODULES = (
    'static.mall.test_housing_villa_edit_sequence_20261203',
    'static.mall.test_housing_villa_add_complete_20261203',
    'static.mall.test_housing_villa_add_batch_20261203',
    'static.mall.test_housing_villa_native_merge',
)


def main():
    previous = json.loads((HERE/'villa_add_complete_transaction_20261203.json').read_bytes())
    contract_path = HERE/'villa_edit_sequence_contract_20261203.json'
    contract = json.loads(contract_path.read_bytes())
    paths = sorted(set([*previous['source_hashes_before'], *(row['path'] for row in contract['sources']),
        str(Path(__file__).resolve()), str(contract_path),
        *(str(ROOT.joinpath(*module.split('.')).with_suffix('.py')) for module in MODULES)]))
    before = {path: sha256(Path(path).read_bytes()).hexdigest() for path in paths}
    for row in contract['sources']:
        if before[row['path']] != row['sha256']:
            raise ValueError(('sequence contract source drift', row['path']))
    from static.mall import emulate_empty_actor as interpreter
    from static.mall import inspect_villa_world_merge_rotation_20261202 as world
    from static.mall import inspect_villa_add_complete_20261203 as add
    decoder, rows, adapter = interpreter.instruction, world.ROWS, add.interpreted
    suite = unittest.defaultTestLoader.loadTestsFromNames(MODULES)
    stream = io.StringIO()
    started = perf_counter()
    result = unittest.TextTestRunner(stream=stream, verbosity=2).run(suite)
    elapsed = perf_counter()-started
    LOG.write_bytes(stream.getvalue().encode('utf-8'))
    matrix_path = HERE/'villa_native_edit_matrix_contract_20261202.json'
    matrix = json.loads(matrix_path.read_bytes())
    actual_cases = {row['name']: row for row in matrix['result']['cases']}
    sequences = {row['scenario']: row for row in contract['cases']}
    matches = []
    for name, scenario, phase_index in (('modify_endpoint_detach','shift_cycle',1),
            ('delete_endpoint','shift_cycle',3), ('delete_middle','delete_middle',1),
            ('delete_all','delete_all',1)):
        runtime, modeled = actual_cases[name], sequences[scenario]['phases'][phase_index]
        runtime_base = 9079256848779968525
        runtime_keys = [(int(row['rid'])-runtime_base,row['kind']) for row in runtime['actions']]
        modeled_keys = [(row['rid']-add.RID,row['kind']) for row in modeled['output']]
        if modeled_keys[:len(runtime_keys)] != runtime_keys:
            raise ValueError(('preserved runtime action identity/order differs', name))
        comparable = []
        for observed, predicted in zip(runtime['actions'], modeled['output']):
            raw = bytes.fromhex(predicted['bytes'])
            position = struct.unpack_from('<3f', raw, 0x34)
            delta = tuple(a-b for a,b in zip(observed['position'],position))
            if delta != (85300.,314950.,46917.375):
                raise ValueError(('preserved runtime translated position differs', name, delta))
            if observed['kind'] != 2:
                if observed['merged'] != predicted['template']:
                    raise ValueError(('preserved runtime effective template differs', name))
                if observed['merged'] and any(abs(a-b) > .000003 for a,b in
                        zip(observed['relative_quaternion'],predicted['quaternion'])):
                    raise ValueError(('preserved runtime effective quaternion differs', name))
            comparable.append(dict(offset=predicted['rid']-add.RID, kind=predicted['kind'], translated_position_matches=True,
                                   effective_merge_compared=observed['kind'] != 2))
        extra = modeled['output'][len(runtime_keys):]
        if extra and (name != 'delete_middle' or [(row['rid']-add.RID,row['kind'],row['template'],row['changed'])
                for row in extra] != [(0,4,0,True),(2,4,0,True)]):
            raise ValueError(('unexpected difference from preserved runtime', name))
        matches.append(dict(case=name, comparable_actions=comparable,
            modeled_extra_zero_merge_updates=[row['rid']-add.RID for row in extra],
            explanation='保留实机输入融合均0；本序列继承Add的802/0/802，删除中间时需额外清除两端融合。'))
    after = {path: sha256(Path(path).read_bytes()).hexdigest() for path in paths}
    report = dict(schema='villa-edit-sequence-transaction-check-v1', as_of='2026-12-03',
        tests=result.testsRun, failures=len(result.failures), errors=len(result.errors),
        skipped=len(result.skipped), passed=result.wasSuccessful(), seconds=elapsed, modules=MODULES,
        source_hashes_before=before, source_hashes_after=after, sources_stable=before == after,
        decoder_restored=interpreter.instruction is decoder, arithmetic_rows_restored=world.ROWS is rows,
        add_adapter_restored=add.interpreted is adapter,
        contract=dict(path=str(contract_path), sha256=before[str(contract_path)]),
        preserved_runtime_comparison=dict(path=str(matrix_path), session=matrix['session'], comparisons=matches,
            limitation='仅比较可比动作身份、平移后位置及有效融合；旧merged输入不同，非全字节相同或新实机运行。'),
        scope='七项新连续动作事务及八项已有Add/墙门/目录回归；真实PurchaseStore临时档，逐阶段原协议解码、重登、重放及失败重试，不启动游戏。')
    REPORT.write_bytes((json.dumps(report, ensure_ascii=False, indent=2)+chr(10)).encode('utf-8'))
    if json.loads(REPORT.read_bytes()) != json.loads(json.dumps(report)):
        raise ValueError('transaction report readback mismatch')
    print(json.dumps(dict(path=str(REPORT), sha256=sha256(REPORT.read_bytes()).hexdigest(),
        tests=result.testsRun, seconds=elapsed, passed=result.wasSuccessful(), sources=len(paths),
        sources_stable=report['sources_stable'], adapters_restored=all(report[key] for key in
            ('decoder_restored','arithmetic_rows_restored','add_adapter_restored')),
        runtime_comparisons=len(matches)), ensure_ascii=False))
    if not result.wasSuccessful() or not all(report[key] for key in
            ('sources_stable','decoder_restored','arithmetic_rows_restored','add_adapter_restored')):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
