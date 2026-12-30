"""离线核对新增QA笔刷的原字段写入；不代替实机编辑与发送验证。"""
import ast
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
from static.mall.emulate_empty_actor import CPU, OUTPUT
from static.mall.inspect_villa_edit_flags_and_refresh_20261201 import run_window
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native, current_vtable_evidence
from static.mall.verify_villa_native_water_20261203 import verify_border_cache, verify_cube_sequence


def main():
    functions = [function_evidence(a) for a in (0x2e2cce0, 0x2e2d6b0, 0x2e2dda0,
        0x2e2dce0, 0x2e2cff0, 0x36dae10, 0x2e2b020)]
    cache_windows = []
    for start, end in ((0x2e30790, 0x2e3088f), (0x100f6a0, 0x100f70d),
                       (0x14b2320, 0x14b24ff), (0x2e30c60, 0x2e30fce),
                       (0x36dd530, 0x36dd84c)):
        code = native.rd(start, end-start)
        decoded = [dict(address=hex(ins.address), bytes=ins.bytes.hex(),
                        asm=(ins.mnemonic+' '+ins.op_str).rstrip())
                   for ins in native.MD.disasm(code, start)]
        if sum(len(bytes.fromhex(row['bytes'])) for row in decoded) != len(code):
            raise ValueError(('原水体缓存指令范围不完整', hex(start), hex(end)))
        cache_windows.append(dict(range=[hex(start), hex(end)], historical_sha256=sha256(code).hexdigest(),
                                  instructions=decoded))
    instructions = {row['address']: row['asm'] for f in functions for row in f['instructions']}
    instructions.update({row['address']: row['asm'] for f in cache_windows for row in f['instructions']})
    checks = {
        '0x2e2ddf9': 'mov qword ptr [rip + 0x43b4da0], rax',
        '0x2e2de07': 'mov dword ptr [r14 + 0x84], eax',
        '0x2e2de0e': 'mov dword ptr [r14 + 0x88], ecx',
        '0x2e2de15': 'mov dword ptr [r14 + 0x8c], edx',
        '0x2e2de22': 'mov dword ptr [r14 + 0x80], eax',
        '0x2e2de3c': 'mov qword ptr [r14 + 0x90], rax',
        '0x2e2de4f': 'mov byte ptr [r14 + 0x98], al',
        '0x2e2d0cb': 'call 0x36cc610',
        '0x2e2d159': 'call 0x36dbce0',
        '0x2e2d026': 'cmp dword ptr [rdx + 4], r15d',
        '0x2e2d045': 'mov rsi, qword ptr [rax + 0x28]',
        '0x2e2d07d': 'test rsi, rsi',
        '0x2e2d080': 'je 0x2e2d190',
        '0x2e2d198': 'call 0x2e317d0',
        '0x2e2d1a5': 'call 0x2e31760',
        '0x36dd53c': 'cmp byte ptr [rcx + 0x182], 0',
        '0x36dd54b': 'movaps xmm6, xmm1',
        '0x36dd54e': 'je 0x36dd763',
        '0x36dd763': 'mov rcx, qword ptr [rcx + 0x48]',
        '0x36dd767': 'cmp dword ptr [rcx + 4], 0',
        '0x36dd770': 'addss xmm0, dword ptr [rcx + 0x10]',
        '0x36dd790': 'jbe 0x36dd7b9',
        '0x36dd792': 'mov dword ptr [rcx + 4], edi',
        '0x2e2d2bf': 'call 0x2e4cba0',
        '0x2e2d9bb': 'call 0x2e31480',
        '0x36dbc0f': 'call 0x2e31c00',
        '0x36dbc2b': 'call 0x36d7e10',
        '0x36dbc5c': 'call 0x1d4f150',
        '0x2e2b0c7': 'mov dword ptr [rax], ebx',
        '0x2e3079c': 'mov r9d, dword ptr [rcx + 0x90]',
        '0x2e307a6': 'mov r10, qword ptr [rcx + 0x88]',
        '0x2e307c5': 'mov rsi, qword ptr [rsi + 0x50]',
        '0x2e307e6': 'lea rbp, [rcx + 0x120]',
        '0x2e307f5': 'mov rdi, qword ptr [rbp + 0x10]',
        '0x2e30800': 'lea rdx, [rdi + 0x20]',
        '0x2e30856': 'mov rcx, qword ptr [rbx + 0x28]',
        '0x2e3085a': 'mov eax, dword ptr [rsi + 8]',
        '0x2e30862': 'mov dword ptr [r14], eax',
        '0x2e30865': 'mov eax, dword ptr [rsi + 0xc]',
        '0x2e30868': 'mov dword ptr [r14 + 0x10], eax',
        '0x2e3086f': 'mov qword ptr [r14 + 8], rcx',
        '0x100f6fb': 'mov dword ptr [rbx + 0x20], eax',
        '0x14b24ca': 'mov dword ptr [rax + 0x20], ecx',
        '0x14b24dd': 'inc dword ptr [rsi + 0x20]',
        '0x2e30eea': 'lea rcx, [rdi + 0x120]',
        '0x2e30fb8': 'call 0x14afe00',
        '0x2e30fbd': 'mov qword ptr [rax], rbx',
    }
    for address, expected in checks.items():
        if instructions[address] != expected:
            raise ValueError((address, expected, instructions[address]))
    tables = [current_vtable_evidence(address, 20) for address in (0x56b8630, 0x56b8768)]
    if tables[0]['entries'][16:20] != ['0x2e2dda0', '0x2e2e200', '0x138cfd0', '0x138cfd0']:
        raise ValueError('原水体笔刷vtable不符')
    if tables[1]['entries'][16:18] != ['0x2e2dce0', '0x2e2dc60']:
        raise ValueError('原水体擦除笔刷vtable不符')
    probes = []
    land = 0x7300000000000001
    for name, desired, previous, style in (('paint_style1', 1, 0, 1), ('erase_style1', 0, 1, 0),
                                           ('paint_style2', 1, 0, 2), ('erase_style2', 0, 1, 0)):
        cpu = CPU(b'')
        brush, row, xy = OUTPUT+0x1000, OUTPUT+0x2000, OUTPUT+0x3000
        cpu.write(brush+0xac, desired, 4)
        cpu.write(brush+0xb0, previous, 4)
        cpu.reg.update(rsi=brush, rbx=0)
        run_window(cpu, 0x2e2cd74, {0x2e2cda0})
        action = cpu.read(brush+0xb4, 4)
        cpu.write(brush+0xb8, land, 8)
        cpu.write(brush+0xf8, style, 1)
        cpu.write(xy, 23, 4)
        cpu.write(xy+4, 23, 4)
        cpu.reg.update(rdi=brush, r14=row, rbx=xy, rsi=0, rdx=0)
        if desired:
            run_window(cpu, 0x2e2ddee, {0x2e2ddf9})
            run_window(cpu, 0x2e2de00, {0x2e2de56})
        else:
            run_window(cpu, 0x2e2dd2e, {0x2e2dd39})
            run_window(cpu, 0x2e2dd40, {0x2e2dd86})
        values = (cpu.read(row+0x78, 4), cpu.read(row+0x80, 4),
            *struct.unpack('<3i', cpu.bytes(row+0x84, 12)),
            cpu.read(row+0x90, 8), cpu.read(row+0x98, 1))
        if values != (3, 0 if desired else 2, 23, 23, 0, land, style):
            raise ValueError(('原笔刷动作字段', name, values))
        probes.append(dict(name=name, constructor_action=action, original_fields=list(values),
            interpreted_instructions=cpu.steps,
            excluded=['实体初始化', '全局临时RID计数', '画刷范围循环与场景校验', '缓存预览与GPU', '网络提交']))
    cache_field_probes = []
    for found in (True, False):
        cpu = CPU(b'')
        source, tree, output = OUTPUT+0x1000, OUTPUT+0x2000, OUTPUT+0x3000
        cpu.write(source+8, 123, 4)
        cpu.write(source+0xc, 7, 4)
        cpu.write(tree+0x28, 0x7e00000000000011, 8)
        cpu.write(output+0x10, 0xaabbccdd, 4)
        cpu.reg.update(rsi=source, rbx=tree, r14=output)
        run_window(cpu, 0x2e30856 if found else 0x2e3087b, {0x2e30873, 0x2e30887})
        values = (cpu.read(output, 4), cpu.read(output+8, 8), cpu.read(output+0x10, 4))
        if values != ((123, 0x7e00000000000011, 7) if found else (0, 0, 0xaabbccdd)):
            raise ValueError(('原包边getter输出字段不符', found, values))
        cache_field_probes.append(dict(hash_key_found=found, original_fields=list(values),
            interpreted_instructions=cpu.steps, scope='仅原输出拷贝分支；非hash/tree查找或实机缓存'))
    rid = 0x7e00000000000011
    saved = dict(water=dict(borders=[[1104, rid, 123, 0., 0., 0., 0., 0., 0., 1.]]))
    populated = dict(border_cache=dict(source='original_voxel_getter_0x2e30790', rid_count=1,
        borders=[dict(index=1104, rid=str(rid), rid_map=str(rid), template=123, native_shape_code=7)]))
    empty = dict(border_cache=dict(source='original_voxel_getter_0x2e30790', rid_count=0, borders=[]))
    cases = [('empty', empty, {}, True), ('populated', populated, saved, True)]
    for key, value in (('index', 1105), ('rid', str(rid+1)), ('rid_map', str(rid+1)), ('template', 124)):
        stale = deepcopy(populated)
        stale['border_cache']['borders'][0][key] = value
        cases.append(('stale_'+key, stale, saved, False))
    for name, rows in (('missing', []), ('duplicate', populated['border_cache']['borders']*2)):
        stale = deepcopy(populated)
        stale['border_cache']['borders'] = rows
        stale['border_cache']['rid_count'] = len(rows)
        cases.append((name, stale, saved, False))
    for key, value in (('rid_count', 2), ('source', 'reply_message')):
        stale = deepcopy(populated)
        stale['border_cache'][key] = value
        cases.append(('invalid_'+key, stale, saved, False))
    consistency_probes = []
    for name, state, persistent, expected_success in cases:
        try:
            verify_border_cache(state, persistent)
            accepted = True
        except ValueError:
            accepted = False
        if accepted != expected_success:
            raise ValueError(('包边缓存审计未区分有效数据与失配', name, accepted))
        consistency_probes.append(dict(name=name, accepted=accepted, expected=expected_success))
    cubes = [[x, y, 0, 1] for x in range(22, 25) for y in range(22, 25)]
    rotated = cubes[1:]+cubes[:1]
    cube_cases = [('native_cache_reorders', cubes, rotated, rotated, True),
        ('missing_cube', cubes, rotated[:-1], rotated[:-1], False),
        ('duplicate_cube', cubes, rotated[:-1]+rotated[:1], rotated[:-1]+rotated[:1], False),
        ('wrong_action_style', [[22, 22, 0, 2]]+cubes[1:], rotated, rotated, False),
        ('wrong_action_position', [[21, 22, 0, 1]]+cubes[1:], rotated, rotated, False),
        ('sender_wire_order_differs', cubes, rotated, cubes, False)]
    cube_sequence_probes = []
    for name, actions, sent, wire, expected_success in cube_cases:
        try:
            verify_cube_sequence(actions, sent, wire, 1)
            accepted = True
        except ValueError:
            accepted = False
        if accepted != expected_success:
            raise ValueError(('水格审计未区分集合一致与发送顺序', name, accepted))
        cube_sequence_probes.append(dict(name=name, accepted=accepted, expected=expected_success))
    sources = []
    for name in ('villa_native_water_20261203.js', 'run_villa_native_water_20261203.py',
                 'verify_villa_native_water_20261203.py', 'run_villa_client_verify_20261128.py'):
        path = Path(__file__).with_name(name)
        if path.suffix == '.py':
            ast.parse(path.read_text(encoding='utf-8'))
        sources.append(dict(path=str(path), sha256=sha256(path.read_bytes()).hexdigest()))
    result = dict(schema='villa-native-water-probe-preflight-v1', passed=True,
        runtime_started=False, scope='本地历史原指令窗口检查新增QA字段；非实机笔刷或发包结果。',
        sources=sources, instruction_checks=checks, probes=probes, tables=tables,
        cache_code_windows=cache_windows, cache_field_probes=cache_field_probes,
        cache_consistency_probes=consistency_probes, cube_sequence_probes=cube_sequence_probes,
        producer_sha256=sha256(Path(__file__).read_bytes()).hexdigest())
    output = Path(__file__).with_name('villa_native_water_probe_preflight_20261203.json')
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    if json.loads(output.read_bytes()) != result:
        raise ValueError('原水体QA预检读回不一致')
    print(json.dumps(dict(output=str(output), passed=True, instruction_checks=len(checks), probes=len(probes),
        cache_field_probes=len(cache_field_probes), cache_consistency_probes=len(consistency_probes)), ensure_ascii=False))


if __name__ == '__main__':
    main()
