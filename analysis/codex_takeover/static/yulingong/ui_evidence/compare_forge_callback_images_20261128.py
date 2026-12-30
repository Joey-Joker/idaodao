"""只比对五段既有 mixed 冶炼回调字节；不启动客户端或反汇编。"""
from pathlib import Path
import ast
import hashlib
import json
import mmap
import struct

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
WORKSPACE = ROOT.parents[1]
PROBE = HERE / 'forge_native_callbacks_probe_20261126.py'
OUTPUT = HERE / 'compare_forge_callback_images_20261128.json'
EXPECTED = {
    'mixed': 'f895a66e9952932d5ca2470227db61479f5d01046b15ec99db73c323a4b07ffd',
    'x64': 'a3d90256e3867759cc69947c73988388057856bd60c0de3f44789726ea3e424b',
    'dx12': 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',
}


def pe_sections(raw):
    if raw[:2] != b'MZ':
        raise ValueError('Current target is not a DOS/PE image')
    pe = struct.unpack_from('<I', raw, 0x3c)[0]
    if raw[pe:pe + 4] != b'PE\0\0':
        raise ValueError('Invalid PE signature')
    machine, count = struct.unpack_from('<HH', raw, pe + 4)
    optional_size = struct.unpack_from('<H', raw, pe + 20)[0]
    optional = pe + 24
    magic = struct.unpack_from('<H', raw, optional)[0]
    if machine != 0x8664 or magic != 0x20b or optional_size < 64:
        raise ValueError('Expected x86-64 PE32+ target')
    image_base = struct.unpack_from('<Q', raw, optional + 24)[0]
    size_of_headers = struct.unpack_from('<I', raw, optional + 60)[0]
    section_table = optional + optional_size
    if section_table + count * 40 > len(raw):
        raise ValueError('PE section table exceeds file')
    sections = []
    for index in range(count):
        offset = section_table + index * 40
        name = raw[offset:offset + 8].rstrip(b'\0').decode('ascii')
        virtual_size, rva, raw_size, raw_pointer = struct.unpack_from('<IIII', raw, offset + 8)
        characteristics = struct.unpack_from('<I', raw, offset + 36)[0]
        if raw_size and raw_pointer + raw_size > len(raw):
            raise ValueError(f'PE raw section exceeds file: {name}')
        sections.append(dict(name=name, virtual_size=virtual_size, rva=rva,
                             raw_size=raw_size, raw_pointer=raw_pointer,
                             characteristics=hex(characteristics),
                             executable=bool(characteristics & 0x20000000)))
    return dict(machine=hex(machine), optional_magic=hex(magic),
                image_base=image_base, image_base_hex=hex(image_base),
                size_of_headers=size_of_headers, sections=sections)


def match_location(pe, offset, size):
    sections = [s for s in pe['sections'] if s['raw_size']
                and s['raw_pointer'] <= offset
                and offset + size <= s['raw_pointer'] + s['raw_size']]
    if len(sections) == 1:
        section = sections[0]
        rva = section['rva'] + offset - section['raw_pointer']
        return dict(section=section['name'], rva=hex(rva),
                    va=hex(pe['image_base'] + rva), executable=section['executable'],
                    rule='ImageBase + section.VirtualAddress + file_offset - section.PointerToRawData')
    if not sections and offset + size <= pe['size_of_headers']:
        return dict(section='PE headers', rva=hex(offset),
                    va=hex(pe['image_base'] + offset), executable=False,
                    rule='ImageBase + header file_offset')
    return dict(mapping='unresolved: full matched range is not contained in one raw section or PE headers')


def main():
    if OUTPUT.exists():
        raise FileExistsError(f'Read existing result instead of overwriting: {OUTPUT}')
    source = PROBE.read_bytes()
    tree = ast.parse(source.decode('utf-8-sig'))
    span_loops = [node for node in ast.walk(tree)
                  if isinstance(node, ast.For) and isinstance(node.target, ast.Tuple)
                  and [name.id for name in node.target.elts] == ['name', 'start', 'end']]
    if len(span_loops) != 1:
        raise ValueError('Expected exactly one named function-span loop in original probe')
    spans = ast.literal_eval(span_loops[0].iter)
    if len(spans) != 5:
        raise ValueError('Expected the five verified mixed physical function spans')
    mixed_path = ROOT / 'tmp/ylg_runtime_image.bin'
    functions = []
    patterns = {}
    with mixed_path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw:
        mixed_sha = hashlib.sha256(raw).hexdigest()
        if mixed_sha != EXPECTED['mixed'] or len(raw) != 143314944:
            raise ValueError(f'Mixed fingerprint mismatch: {len(raw)} bytes, {mixed_sha}')
        mixed_identity = dict(path=str(mixed_path), bytes=len(raw), sha256=mixed_sha,
                              expected_sha256=EXPECTED['mixed'], sha256_matches=True)
        for name, start, end in spans:
            pattern = raw[start:end]
            if len(pattern) != end - start:
                raise ValueError(f'Incomplete mixed source span: {name}')
            patterns[name] = pattern
            functions.append(dict(name=name, mixed_file_offset=hex(start),
                                  mixed_end_exclusive=hex(end), bytes=len(pattern),
                                  sha256=hashlib.sha256(pattern).hexdigest()))
    results = []
    for kind, path in (('x64', WORKSPACE / 'WuXia_Client_x64.exe'),
                       ('dx12', WORKSPACE / 'XVersion/WuXia_Client_dx12.exe')):
        with path.open('rb') as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as raw:
            sha = hashlib.sha256(raw).hexdigest()
            if sha != EXPECTED[kind]:
                raise ValueError(f'{kind} SHA256 mismatch: {sha}')
            pe = pe_sections(raw)
            comparisons = []
            for name, start, end in spans:
                pattern = patterns[name]
                same = raw[start:end]
                if len(same) != len(pattern):
                    raise ValueError(f'{kind} file does not contain full same-offset span: {name}')
                differing = [index for index, (a, b) in enumerate(zip(pattern, same)) if a != b]
                first = differing[0] if differing else None
                hits = []
                offset = raw.find(pattern)
                while offset != -1:
                    hits.append(dict(file_offset=hex(offset), end_exclusive=hex(offset + len(pattern)),
                                     **match_location(pe, offset, len(pattern))))
                    offset = raw.find(pattern, offset + 1)
                comparisons.append(dict(name=name, exact_full_function_hit_count=len(hits),
                    exact_full_function_hits=hits,
                    same_physical_offset=dict(start=hex(start), end_exclusive=hex(end),
                        bytes_compared=len(pattern), byte_equal=not differing,
                        equal_bytes=len(pattern) - len(differing), different_bytes=len(differing),
                        target_range_sha256=hashlib.sha256(same).hexdigest(),
                        first_difference=None if first is None else dict(relative_offset=hex(first),
                            mixed_and_target_file_offset=hex(start + first),
                            mixed_byte=hex(pattern[first]), target_byte=hex(same[first])))))
            results.append(dict(kind=kind, path=str(path), bytes=len(raw), sha256=sha,
                                expected_sha256=EXPECTED[kind], sha256_matches=True,
                                pe=pe, functions=comparisons))
    result = dict(schema='forge-callback-image-exact-comparison-v1',
        source_probe=dict(path=str(PROBE), sha256=hashlib.sha256(source).hexdigest(),
                          span_source='AST literal tuple: for name, start, end; physical offsets, end exclusive'),
        mixed=mixed_identity, functions=functions, targets=results,
        search_scope='Only the five complete byte patterns, all occurrences in each of the two complete current PE files; same physical offsets compared separately.',
        va_boundary='VA computed only for actual full-pattern hits, using that current PE section table; no mixed -0x400000 assumption. These are preferred static VAs, not runtime ASLR addresses.',
        negative_result_boundary='零命中仅说明指定整段字节没有在该当前文件中精确复现，不能认定函数不存在；不能据此直接移植 mixed 地址或行为结论。',
        operations='Read-only mmap of three images; no disassembly, client launch, live process/save access or tests. Only this script and its new JSON are output artifacts.')
    with OUTPUT.open('x', encoding='utf-8', newline='\n') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps(dict(output=str(OUTPUT), sha256_verified=3,
        comparisons=[dict(target=t['kind'], functions=[dict(name=f['name'],
            hits=f['exact_full_function_hit_count'],
            same_offset_equal=f['same_physical_offset']['byte_equal'],
            different_bytes=f['same_physical_offset']['different_bytes'])
            for f in t['functions']]) for t in results]), ensure_ascii=False))


if __name__ == '__main__':
    main()