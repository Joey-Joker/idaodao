"""复核原合并记录写入独立外观字段，并保留历史转储身份与边界。"""
from hashlib import sha256
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence
import housing_villa_catalog as catalog


if __name__ == '__main__':
    source = Path(__file__).with_name('villa_entity_create_transform_contract_20261130.json')
    prior = json.loads(source.read_bytes())
    functions = [function_evidence(address) for address in (0x36D4570, 0x36D48F0, 0x36D4B20, 0x36D0450)]
    instructions = {row['address']: row['asm'] for f in functions for row in f['instructions']}
    checks = {
        '0x36d4623': 'call 0x36d5360',
        '0x36d4630': 'mov dword ptr [rax + 0x4c], ecx',
        '0x36d4637': 'movups xmmword ptr [rax + 0x50], xmm0',
        '0x36d497d': 'mov dword ptr [rax + 0x4c], ecx',
        '0x36d4984': 'movups xmmword ptr [rax + 0x50], xmm0',
        '0x36d4bb0': 'call 0x36d5360',
        '0x36d4bbd': 'mov dword ptr [rax + 0x4c], ecx',
        '0x36d4bc4': 'movups xmmword ptr [rax + 0x50], xmm0',
        '0x36d0d75': 'mov dword ptr [rbx + 0x4c], eax',
        '0x36d0d7b': 'mov dword ptr [rbx + 0x50], eax',
        '0x36d0d87': 'mov dword ptr [rbx + 0x58], eax',
        '0x36d0d8d': 'mov dword ptr [rbx + 0x5c], eax',
    }
    for address, expected in checks.items():
        if instructions[address] != expected:
            raise ValueError((address, expected, instructions[address]))
    variants = {tid: row for tid, row in catalog.furniture().items() if tid in (1479, 1480, 1481, 1482)}
    if any(int(variants[tid]['iBindEntityId']) != 1479 for tid in (1480, 1481, 1482)):
        raise ValueError('原家具变体的材料绑定不一致')
    report = dict(schema='villa-merged-state-contract-v1', as_of='2026-12-01',
        identity=prior['identity'], previous_report_sha256=sha256(source.read_bytes()).hexdigest(),
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
        instruction_checks=checks, functions=functions, variant_rows=variants,
        observations=[
            '7211/7212/7213在处理完整实体数组后，按merged RID查找已有实体；未命中的RID不创建实体。',
            'merged模板号写入实体+0x4c，四个浮点写入+0x50..0x5f；完整家具基础字段不由该循环重写。',
            '场景布局复制保留独立外观字段；1479的1480/1481/1482变体通过原iBindEntityId绑定原材料。'],
        local_implementation=[
            '将独立外观记录按实体RID保存在原布局事务中，材料扣还继续依据完整原实体与bag_sources。',
            '同地块新建临时RID重映射；只允许现存或本次新增且不会被回收的实体，拒绝重复RID及不匹配的材料变体。',
            '模板0原样保存并重发零覆盖字段；方案旋转同步变换独立外观四元数。'],
        limits=[
            'REA可打开目标，但IDA analyze_function返回fetch failed；已关闭目标，使用已有历史转储，不声称新反编译或实时执行。',
            '每段历史代码和当前PE的相等性分别保存在functions；不把历史转储当作实时字节。',
            '跨地块合并与完整自动融合生成规则未实现；此报告不构成客户端画面验收。'])
    output = Path(__file__).with_name('villa_merged_state_contract_20261201.json')
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    reread = json.loads(output.read_bytes())
    if reread['producer_sha256'] != sha256(Path(__file__).read_bytes()).hexdigest():
        raise ValueError('核验报告producer不符')
    print(json.dumps(dict(report=str(output), instruction_checks=len(checks),
        ranges=[dict(range=f['range'], historical_equals_current_pe=f['historical_equals_current_pe'])
                for f in functions]), ensure_ascii=False))
