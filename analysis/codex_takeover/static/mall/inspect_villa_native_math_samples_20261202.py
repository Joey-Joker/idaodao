"""将隔离DX12实机数学槽返回值与当前CRT逐位对照。"""
import ctypes
from hashlib import sha256
import json
from pathlib import Path
import struct


HERE = Path(__file__).resolve().parents[2]
SESSION = '8fcce98fa1574e64831252fa6fcb7878'


def main():
    hook = HERE/'offline_sessions'/f'{SESSION}.hook.jsonl'
    session = HERE/'offline_sessions'/f'{SESSION}.json'
    messages = [json.loads(line) for line in hook.read_text(encoding='utf-8').splitlines()]
    samples = [row['payload'] for row in messages
               if row.get('payload', {}).get('kind') == 'villa_native_math_samples']
    if len(samples) != 1 or not samples[0]['completed']:
        raise ValueError('实机数学样本未完整且唯一完成')
    crt_path = Path('C:/Windows/System32/ucrtbase.dll')
    binding_path = Path(__file__).with_name('villa_math_binding_contract_20261202.json')
    binding = json.loads(binding_path.read_bytes())
    crt_hash = sha256(crt_path.read_bytes()).hexdigest()
    if crt_hash != binding['identity']['crt_sha256']:
        raise ValueError('CRT与原数学对照版本不同')
    crt = ctypes.CDLL(str(crt_path))
    expected_counts = dict(roundf=9, sqrtf=6, sinf=8, cosf=8, acosf=6)
    if {row['expected']: len(row['samples']) for row in samples[0]['rows']} != expected_counts:
        raise ValueError('五槽37组实机样本不完整')
    comparisons = []
    for row in samples[0]['rows']:
        fn = getattr(crt, row['expected'])
        fn.argtypes = [ctypes.c_float]
        fn.restype = ctypes.c_float
        for sample in row['samples']:
            argument = struct.unpack('<f', struct.pack('<I', sample['argument_bits']))[0]
            reference_bits, = struct.unpack('<I', struct.pack('<f', fn(argument)))
            comparisons.append(dict(slot=hex(row['slot']), candidate=row['expected'],
                observed_target=row['target'], argument_bits=f"{sample['argument_bits']:08x}",
                observed_bits=f"{sample['return_bits']:08x}", reference_bits=f'{reference_bits:08x}',
                equal=reference_bits == sample['return_bits']))
    if not all(row['equal'] for row in comparisons):
        raise ValueError(('实机数学返回与CRT有差异', comparisons))
    record = json.loads(session.read_bytes())
    if record['state'] != 'complete' or record['cleanup_errors']:
        raise ValueError('隔离会话未正常完成清理')
    runtime_backup = HERE/'backups/villa_native_batch_20261202'
    verification_path = runtime_backup/'native_verification.json'
    verification = json.loads(verification_path.read_bytes())
    expected_rid = 9079256848779968519
    edits = [row for row in verification['observations'] if row['kind'] == 'villa_verify_edit']
    if (not all(verification[key] for key in
                ('native_scene_synced', 'native_player_grounded', 'native_return_loaded'))
            or [row['entity'] for row in edits] != [expected_rid]*3
            or [row['version'] for row in edits] != [19, 20, 21]
            or [row['remaining'] for row in edits] != [2, 2, 3]):
        raise ValueError('本次普通墙实机验收记录不符')
    producers = [Path(__file__), Path(__file__).with_name('villa_native_math_samples_20261202.js'),
                 runtime_backup/'math_samples_villa_native_math_observer_20261202.js',
                 runtime_backup/'villa_native_observer_20261128.js',
                 runtime_backup/'run_villa_ground_probe_20261202.py']
    report = dict(schema='villa-native-math-samples-v1', as_of='2026-12-02', session=SESSION,
        sources=[dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest())
                 for path in [hook, session, verification_path, binding_path, *producers]],
        game_sha256=record['game_sha256'], crt=dict(path=str(crt_path), sha256=crt_hash),
        native_thread=samples[0]['thread'], comparisons=comparisons,
        verification=verification, cleanup_errors=record['cleanup_errors'],
        findings=['五个当前DX12 IAT槽在原7211处理线程完成37组有限输入调用。',
                  '所有返回float32位模式均与当前ucrtbase.dll候选函数一致，含取整半值和正负零。',
                  '同次隔离801普通墙完成自然落地、创建、移动、回收和返回；未触发候选强制落地。'],
        limitations=['37个样本不能证明全输入域等价，也未保留目标导出符号的实机解析。',
                     '数学槽调用不是原UI预览融合动作；未证明Add/Modify/Delete融合批次或视觉效果。'],
        production_changed=False, official_services_contacted=False, production_role_saves_modified=False)
    output = Path(__file__).with_name('villa_native_math_samples_contract_20261202.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes())['comparisons'] != comparisons:
        raise ValueError('实机数学对照报告读回不符')
    print(json.dumps(dict(path=str(output), samples=len(comparisons),
                         bit_equal=sum(row['equal'] for row in comparisons)), ensure_ascii=False))


if __name__ == '__main__':
    main()
