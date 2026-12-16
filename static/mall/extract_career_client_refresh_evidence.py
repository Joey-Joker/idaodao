"""从既有历史代码捕获提取有限窗口，不连接REA或执行客户端。"""
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(__file__).with_name('career_client_refresh_evidence.json')
WINDOWS = {
    'gender_result_callback': (0x1D26050, 0x45),
    'gender_success_handler': (0x2817010, 0x380),
    'gender_model_projection_helper': (0x1B94AE0, 0x180),
    'dual_career_slot_projection': (0x286A2E0, 0x1F0),
    'dual_career_unlock_callback': (0x1D35B50, 0x220),
}

if __name__ == '__main__':
    assert sys.dont_write_bytecode, '使用-B，禁止写共享源码缓存'
    if OUTPUT.exists():
        raise FileExistsError(f'保留已有证据：{OUTPUT}')
    sys.path.insert(0, str(ROOT / 'static'))
    import current_listen_static as capture

    windows = {}
    for name, (address, size) in WINDOWS.items():
        region = next(r for r in capture.MAP['regions']
                      if r['va'] <= address and address + size <= r['va'] + r['size'])
        offset = region['off'] + address - region['va']
        raw = capture.DUMP[offset:offset + size]
        assert len(raw) == size and capture.rd(address, size) == raw
        instructions = [dict(va=hex(i.address), bytes=i.bytes.hex(), mnemonic=i.mnemonic, operands=i.op_str)
                        for i in capture.MD.disasm(raw, address)]
        windows[name] = dict(va=hex(address), dump_file_offset=offset, requested_bytes=size,
                             raw_sha256=hashlib.sha256(raw).hexdigest(), raw_hex=raw.hex(),
                             decoded_bytes=sum(len(bytes.fromhex(i['bytes'])) for i in instructions),
                             instructions=instructions)
    result = dict(
        schema='career-client-refresh-static-windows-v1',
        recorded_at=datetime.now().astimezone().isoformat(),
        source=dict(dump=str(capture.DUMP_PATH), size=len(capture.DUMP),
                    sha256=hashlib.sha256(capture.DUMP).hexdigest(),
                    map=str(capture.MAP_PATH),
                    map_sha256=hashlib.sha256(capture.MAP_PATH.read_bytes()).hexdigest(),
                    current_pe_used_for_metadata_only=str(capture.EXE_PATH),
                    current_pe_image_base=hex(capture.IB)),
        windows=windows,
        limitations=['历史捕获静态指令，不是本次运行观察或服务器执行代码',
                     '地址为历史VA，五个窗口字节全部来自dump，未使用当前PE原始字节兜底',
                     '窗口不声明完整函数、完整控制流或间接调用目标已恢复',
                     '可证实客户端成功路径依赖；不能补足资格谓词、持久化与全事务规则'])
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(dict(output=str(OUTPUT), dump_sha256=result['source']['sha256'],
                          windows={name: value['raw_sha256'] for name, value in windows.items()}),
                     ensure_ascii=False))
