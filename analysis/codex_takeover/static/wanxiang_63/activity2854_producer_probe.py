"""只读扫描指定历史dump的直接引用；不连接分析服务，不执行客户端。"""
import argparse
import bisect
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import struct

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
ROOT = PROJECT.parents[1]
spec = importlib.util.spec_from_file_location('activity2854_native', PROJECT / 'static/current_listen_static.py')
n = importlib.util.module_from_spec(spec)
spec.loader.exec_module(n)
exception = n.PE.OPTIONAL_HEADER.DATA_DIRECTORY[3]
PData = n.PE.get_data(exception.VirtualAddress, exception.Size)
FUNCTIONS = [(a+n.IB, b+n.IB, c+n.IB) for a, b, c in struct.iter_unpack('<III', PData) if a and a < b]
STARTS = [x[0] for x in FUNCTIONS]


def procedure(va):
    i = bisect.bisect_right(STARTS, va)-1
    if i >= 0 and FUNCTIONS[i][0] <= va < FUNCTIONS[i][1]:
        a, b, c = FUNCTIONS[i]
        return dict(start=hex(a), end_exclusive=hex(b), unwind=hex(c),
                    boundary_source='current PE exception directory, not historical symbol identity')


def evidence(va, size, decode=True):
    raw = n.rd(va, size)
    if len(raw) != size:
        raise ValueError(f'incomplete read: {va:#x}+{size:#x}')
    for region in n.MAP['regions']:
        if region['va'] <= va and va+size <= region['va']+region['size']:
            path, offset = n.DUMP_PATH, region['off']+va-region['va']
            break
    else:
        path, offset = n.EXE_PATH, n.PE.get_offset_from_rva(va-n.IB)
    result = dict(file=path.relative_to(ROOT).as_posix(), offset=offset, va=hex(va),
                  length=size, sha256=hashlib.sha256(raw).hexdigest(), bytes=raw.hex())
    if decode:
        result['instructions'] = [dict(va=hex(ins.address), bytes=ins.bytes.hex(),
                                      instruction=ins.mnemonic+' '+ins.op_str)
                                  for ins in n.MD.disasm(raw, va)]
    return result


def xrefs(targets):
    hits = []
    for region in n.MAP['regions']:
        code = n.DUMP[region['off']:region['off']+region['size']]
        for match in re.finditer(rb'[\xe8\xe9]', code):
            at = match.start()
            if at+5 > len(code):
                continue
            va = region['va']+at
            target = va+5+struct.unpack_from('<i', code, at+1)[0]
            if target in targets:
                hits.append(dict(kind='call_rel32' if code[at] == 0xe8 else 'jmp_rel32',
                                 target=hex(target), site=hex(va), procedure=procedure(va),
                                 source=evidence(va, 5)))
        for match in re.finditer(rb'[\x48\x4c][\x8d\x8b\x89][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]', code):
            at = match.start()
            if at+7 > len(code):
                continue
            va = region['va']+at
            target = va+7+struct.unpack_from('<i', code, at+3)[0]
            if target in targets:
                hits.append(dict(kind='rip_relative_candidate', target=hex(target),
                                 site=hex(va), procedure=procedure(va), source=evidence(va, 7)))
    # Pointer storage may be outside saved text. Limit this pass to PE file-backed sections.
    for section in n.PE.sections:
        raw = section.get_data()
        for target in sorted(targets):
            for match in re.finditer(re.escape(struct.pack('<Q', target)), raw):
                va = n.IB+section.VirtualAddress+match.start()
                hits.append(dict(kind='qword_pointer_candidate_in_disk_PE', target=hex(target),
                                 site=hex(va), source=dict(
                                     file=n.EXE_PATH.relative_to(ROOT).as_posix(),
                                     offset=section.PointerToRawData+match.start(),
                                     va=hex(va), length=8, bytes=match.group().hex(),
                                     sha256=hashlib.sha256(match.group()).hexdigest())))
    return hits


def identities():
    result = []
    for path in (n.EXE_PATH, n.DUMP_PATH, n.MAP_PATH):
        with path.open('rb') as f:
            digest = hashlib.file_digest(f, 'sha256').hexdigest()
        result.append(dict(file=path.relative_to(ROOT).as_posix(), size=path.stat().st_size, sha256=digest))
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('operation', choices=('xrefs', 'dis', 'identity'))
    parser.add_argument('numbers', nargs='*', type=lambda x: int(x, 0))
    args = parser.parse_args()
    if args.operation == 'xrefs':
        result = xrefs(set(args.numbers))
    elif args.operation == 'dis':
        result = evidence(*args.numbers)
    else:
        result = identities()
    print(json.dumps(result, ensure_ascii=False, indent=2))
