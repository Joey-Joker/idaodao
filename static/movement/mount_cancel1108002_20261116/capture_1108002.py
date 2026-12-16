"""Capture one original static SkillData row from an already owned session.

No startup, Frida/debugger attachment, game call/input, network, role or save read.
Explicit --session is required for RPM. --check-sources never opens a process.
"""
from pathlib import Path
import argparse
import hashlib
import json
import struct
import sys
import types

sys.dont_write_bytecode = True
CORE = Path('D:/天涯明月刀/analysis/codex_takeover')
OUT = Path(__file__).resolve().parent
SID = 1108002
PINNED = {
    'read_entry_buff_conditions.py': '293aeb3355f0bd37933d9c9fa63772a50d3b1df5588762b4aa486bc6e1a9e58e',
    'read_tiger_tail_skill_conditions.py': '16db13fa23fb8e9bb46ffa63a6504dae8762d15b6ec0fff0df8e1b33ed7c864a',
    'read_panel_attributes.py': '348defa4861fcb230b4e3003abcf283df2eebc72db2b6b308d81eb3a3c643ec9',
    'offline_prototype.py': '6f4709208936349b13ead193ec96bd109366e916a8af7716a392948432a3b099',
    'static/combat/entry_buff_condition_reader.py': '651256b1c0ecaa7716d227134e9949037dbf0bd40e243d6fd541396c82a9577e',
    'static/combat/tiger_tail_condition_reader.py': '525df2282a3db56bdae589b7a4b7db62b46c5813351e15a8781db83daccaa704',
    'static/learning/resource_reader.py': 'f41215a49c5ac8dde5b1a073df14ddec0d36e2eb97147e47a7a64b6cb2b33a6a',
    'static/movement/special_jump_resource_reader.py': '45fbe4f238df2947e0cf9d108c0c316b5ff724a6b4253109801851892793cb75',
    'static/combat/gaibang_skill_lookup_native.json': '4d46764b7c1a7b00d051dd726aaf05f5fe76962561b201e68511794242a11820',
    'static/movement/97ee5dbdee424130bfc03c0e3d2b8a7d_buff_resource_events.json': '17016b461a20fac68b32018f5c4fce367c8047700b864321487ee1ffc51d7c4d',
}
REQUEST = dict(
    schema='exact-original-mounted-replacement-1108002-v1', read_only=True,
    batches=[dict(name='mount_cancel', skill_ids=[SID], buff_ids=[])],
    expected_prefix={},
    derivation='Original behavior11028 type41 source1108001 -> destination1108002',
)
REQUEST_SHA = hashlib.sha256(json.dumps(REQUEST, sort_keys=True).encode()).hexdigest()


def check_sources(_request=None):
    actual = {p: hashlib.sha256((CORE / p).read_bytes()).hexdigest() for p in PINNED}
    changed = [p for p in PINNED if actual[p] != PINNED[p]]
    if changed:
        raise ValueError('Reviewed reader/source changed: ' + ', '.join(changed))
    actual[str(Path(__file__).resolve())] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    return actual


def capture(rd, base, proof, exe_hash, request):
    import read_entry_buff_conditions as owner
    from static.movement import special_jump_resource_reader as original
    guards = owner.validate_code_guards(rd, base, proof, exe_hash)
    namespace = dict(original.read_special_jump_resources.__globals__,
        BATCHES=('mount_cancel',), load_request=lambda: REQUEST, REQUEST_SHA=REQUEST_SHA)
    reader = types.FunctionType(original.read_special_jump_resources.__code__, namespace)
    reader.__kwdefaults__ = original.read_special_jump_resources.__kwdefaults__
    data = reader(rd, base, 'mount_cancel')
    if (data['requested'] != [SID] or data['requested_buffs'] or data['missing']
            or data['missing_buffs'] or not data['stable'] or data['truncated']
            or not data['fixed_capture_complete'] or len(data['rows']) != 1):
        raise ValueError('Complete immutable exact1108002 source required')
    row = data['rows'][0]
    raw = bytes.fromhex(row['raw_hex'])
    if (row['id'] != SID or len(raw) != 0x238
            or list(struct.unpack_from('<32I', raw)) != row['words']
            or hashlib.sha256(raw).hexdigest() != row['raw_sha256']
            or set(row['functions']) != set(original.FUNCTION_OFFSETS)):
        raise ValueError('Original FullSkill identity/raw/eight-callback integrity failed')
    # Same string fields used by the existing mount_flight resource collector.
    followed = {}
    def read_text(pointer):
        if not pointer:
            return ''
        chunks = b''
        for offset in range(0, 4096, 32):
            part = rd(pointer + offset, 32)
            followed[(pointer + offset, 32)] = part
            chunks += part
            if b'\0' in part:
                return chunks.split(b'\0', 1)[0].decode('utf-8')
        raise ValueError('Original mount control text exceeds4KiB')
    row['texts'] = {name: read_text(struct.unpack_from('<Q', raw, offset)[0])
                    for name, offset in (('tips', 0x1a8), ('name', 0x1b8))}
    for (pointer, size), expected in followed.items():
        if rd(pointer, size) != expected:
            raise ValueError('Original mount control text changed')
    if rd(int(row['definition'], 16), 0x238) != raw:
        raise ValueError('Original mount control definition changed after text read')
    context_after_text = original.resource_context(rd, base)
    if context_after_text != {k: data['context_after'][k] for k in context_after_text}:
        raise ValueError('Original resource context changed after text read')
    owner.validate_code_guards(rd, base, proof, exe_hash)
    data['capture_complete'] = True
    return dict(conditions=data, native_lookup_code_guards=guards)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check-sources', action='store_true')
    mode.add_argument('--session')
    args = parser.parse_args()
    check_sources()
    if args.check_sources:
        print(json.dumps(dict(source_check='passed', pinned_sources=len(PINNED),
            request=REQUEST, process_access=False), ensure_ascii=False))
        return
    sys.path.insert(0, str(CORE))
    import read_entry_buff_conditions as owner
    owner.validate_session(args.session)
    destination = OUT / (args.session + '_1108002_resources.json')
    error_path = OUT / (args.session + '_1108002_resources.error.json')
    if destination.exists() or error_path.exists():
        raise FileExistsError('This exact session capture/error already exists')
    bounds = dict(owner.BoundedRead.__call__.__globals__, MAX_BYTES=1024*1024, MAX_SECONDS=10.)
    init = types.FunctionType(owner.BoundedRead.__init__.__code__, bounds)
    init.__kwdefaults__ = owner.BoundedRead.__init__.__kwdefaults__
    bounded = type('MountCancelRead', (), dict(__init__=init,
        __call__=types.FunctionType(owner.BoundedRead.__call__.__code__, bounds)))
    runner = types.FunctionType(owner.run.__code__, dict(owner.run.__globals__,
        load_request=lambda: REQUEST, source_hashes=check_sources, capture=capture,
        BoundedRead=bounded, MAX_BYTES=1024*1024, MAX_SECONDS=10.))
    try:
        result = runner(args.session)
    except Exception as error:
        with error_path.open('x', encoding='utf-8') as stream:
            json.dump(dict(read_only=True, session=args.session, error=repr(error)), stream,
                      ensure_ascii=False, indent=2)
        raise
    result.update(schema='owned-original-mount-cancel1108002-v1', request=REQUEST,
                  request_sha256=REQUEST_SHA, process_handle_closed=True)
    with destination.open('x', encoding='utf-8') as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
    print(destination)


if __name__ == '__main__':
    main()
