"""保存原预览移动、放置阻止标志和左键提交到融合分派器的静态边界。"""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from static.mall.inspect_villa_entity_create_transform_20261130 import (
    current_vtable_evidence, function_evidence, native)
from static.mall.inspect_villa_building_resource_boundary_20261201 import window


def main():
    functions = [function_evidence(va) for va in (0x36E00C0, 0x36CC610, 0x36E6220,
        0x36E4EB0, 0x36DBCE0, 0x1B172E0, 0x1B17320)]
    dispatch = function_evidence(0x36DAE10)['instructions']
    index = next(i for i, row in enumerate(dispatch) if row['address'] == '0x36db269')
    dispatch_window = window(int(dispatch[index-8]['address'], 16), int(dispatch[index+5]['address'], 16))
    asm = {row['address']: row['asm'] for f in functions+[dispatch_window] for row in f['instructions']}
    checks = {
        '0x36e018f': 'call 0x2749d90',
        '0x36e01d7': 'call 0x36cc3d0',
        '0x36e0236': 'mov rsi, qword ptr [rax + 0x28]',
        '0x36e02b6': 'call 0x36e4a40',
        '0x36e0322': 'call qword ptr [rax + 0x60]',
        '0x36e0332': 'call qword ptr [rax + 0x18]',
        '0x36cc6e0': 'add r14, 0xa8',
        '0x36cc6fa': 'call 0x36d2e10',
        '0x36cc6ff': 'cmp dword ptr [rsi + 0x20], 0',
        '0x36cc718': 'mov byte ptr [rsi + 0x80], 1',
        '0x36e6312': 'call 0x1511480',
        '0x36e6319': 'je 0x36e67d8',
        '0x36e6369': 'call 0x36dcea0',
        '0x36e6370': 'je 0x36e671b',
        '0x36e6473': 'call 0x36d1a00',
        '0x36e6478': 'movzx r12d, al',
        '0x36e653e': 'sete al',
        '0x36e6541': 'mov byte ptr [rcx + 0x81], al',
        '0x36e67a4': 'mov byte ptr [rax + 0x81], 1',
        '0x36e4ef7': 'jne 0x36e4f4c',
        '0x36e4f26': 'mov qword ptr [r14 + 0x88], rax',
        '0x36e5084': 'cmp byte ptr [rdi + 0x81], 0',
        '0x36e508b': 'je 0x36e513b',
        '0x36e5136': 'jmp 0x36e51cb',
        '0x36e517b': 'call 0x36dbce0',
        '0x36dbf2f': 'call 0x1b17020',
        '0x36dbf8b': 'call 0x36dae10',
        '0x1b172ff': 'call 0x36dae10',
        '0x1b1733f': 'call 0x36dae10',
        '0x36db269': 'call 0x2e26110',
    }
    for address, expected in checks.items():
        assert asm[address] == expected, (address, asm[address])
    tool = current_vtable_evidence(0x5793410, 2)
    assert tool['complete_object_locator']['type_name'] == '.?AVAlignMove@PlacePlaneModel@@'
    assert tool['entries'][1] == '0x36e6220'
    path = Path(__file__).with_name('villa_preview_gate_contract_20261203.json')
    result = dict(schema='villa-original-preview-gates-v1', as_of='2026-12-03',
        producer=dict(path=str(Path(__file__)), sha256=sha256(Path(__file__).read_bytes()).hexdigest()),
        exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
        historical_dump_sha256=sha256(native.DUMP).hexdigest(),
        functions=functions, dispatch_window=dispatch_window, instruction_checks=checks, align_tool=tool,
        gates=dict(project_ray='0x1511480', query_ray='0x36dcea0',
            placement_validation='0x36d1a00', blocked_byte='preview_context+0x81',
            input='0x36e4eb0', automatic_command='0x36dbce0', fusion_dispatch='0x2e26110'),
        observations=[
            'AlignMove从原投射/射线查询路径取得落点，验证返回值取反写入+81；射线查询失败分支也置+81为1。',
            '原左键释放路径在+81非0时跳过自动建造命令；不能清标志或伪造落点来宣称修好。',
            '预览上下文的开头是容器数据；本报告不把该上下文当作带虚表的场景实体。'],
        limits=[
            '静态调用链不证明实机执行过某个内部入口；真实采样与历史解密指令分别保留。',
            '尚未区分实机+81为1来自射线未命中还是放置校验失败，不能据此认定游戏根因。',
            '两处点位相关IAT槽尚未读取实际导出，不将其具体Windows API名称当作已验证事实。'])
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    assert json.loads(path.read_bytes())['producer']['sha256'] == sha256(Path(__file__).read_bytes()).hexdigest()
    print(json.dumps(dict(report=str(path), instruction_checks=len(checks),
        align_tool=tool['complete_object_locator']['type_name']), ensure_ascii=False))


if __name__ == '__main__':
    main()
