"""Phase8：仅复核保存字节中的 primary/driver/RawSocket/句柄边。"""
import hashlib
import io
import json
from pathlib import Path
import struct
import time
import unittest

from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86_const import X86_OP_IMM, X86_OP_MEM, X86_REG_RIP
import pefile


HERE = Path(__file__).resolve().parent
WORKSPACE = HERE.parents[3]
STEM = Path(__file__).with_suffix('')
BASE = 0x400000
DUMP = WORKSPACE / 'analysis/protect/out/client_text_nr2.bin'
MAP = WORKSPACE / 'analysis/protect/out/client_text_nr2.map.json'
EXE = WORKSPACE / 'XVersion/WuXia_Client_dx12.exe'
EXPECTED = {
    DUMP: 'f7659d1b76cd17a0d6c860668d17c8db182eecbb15921ae413545bc16895e061',
    MAP: 'b0d84a37c7857b9afbba043c800c518e1edc1c7c62b1fb8ff6e51da2f0475638',
    EXE: 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063',
}
WINDOWS = {
    'primary_driver_install': (0x1D506D3, 0x1D50778),
    'driver_connect': (0x3D35150, 0x3D3520F),
    'connect_helper': (0x47DA0B0, 0x47DA1E8),
    'raw_constructor_head': (0x38E7CE0, 0x38E7CFA),
    'driver_receive': (0x3D353B0, 0x3D353D1),
    'raw_select': (0x38E7F40, 0x38E7F8D),
    'raw_receive_head': (0x38E7DA0, 0x38E7DCB),
    'socket_factory_dispatch': (0x47DA520, 0x47DA55A),
    'socket_factory_jump_table': (0x47DA5CC, 0x47DA5E8),
    'connect_import_call': (0x40AFDA0, 0x40AFDD0),
    'tcp_socket_thunk': (0x40AFF20, 0x40AFF31),
}
SOURCE_PATHS = [
    'analysis/codex_takeover/static/travel/socket_receive_state.py',
    'analysis/codex_takeover/static/travel/socket_receive_queue_state.py',
    'analysis/codex_takeover/static/travel/RECEIVE_PUMP_AUDIT.txt',
    'analysis/codex_takeover/static/dungeons/dungeon_transport_probe.js',
    'analysis/codex_takeover/raw_socket_capacity.py',
    'analysis/codex_takeover/static/protocol/network_receive.txt',
    'analysis/codex_takeover/static/protocol/native_update_full.txt',
    'analysis/codex_takeover/static/protocol/RAW_CAPACITY_AUDIT.txt',
    'analysis/codex_takeover/native_local_server.py',
]


def sha_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


REGIONS = json.loads(MAP.read_text(encoding='utf-8'))['regions']


def saved_bytes(va, size):
    matches = [r for r in REGIONS
               if r['va'] <= va and va + size <= r['va'] + r['size']]
    if len(matches) != 1:
        raise ValueError(f'saved dump missing exact range {va:#x}..{va + size:#x}')
    region = matches[0]
    offset = region['off'] + va - region['va']
    with DUMP.open('rb') as stream:
        stream.seek(offset)
        data = stream.read(size)
    if len(data) != size:
        raise ValueError(f'short saved dump read {va:#x}..{va + size:#x}')
    return data, offset


PE = pefile.PE(str(EXE), fast_load=True)
MD = Cs(CS_ARCH_X86, CS_MODE_64)
MD.detail = True
SOURCES = {name: (WORKSPACE / name).read_bytes() for name in SOURCE_PATHS}
CAPTURED = {name: saved_bytes(begin, end - begin)
            for name, (begin, end) in WINDOWS.items()}


class Phase8StaticEdgeTests(unittest.TestCase):
    def exact(self, va, expected):
        self.assertEqual(saved_bytes(va, len(bytes.fromhex(expected)))[0].hex(), expected)

    def direct_call(self, va, target):
        insn = next(MD.disasm(saved_bytes(va, 5)[0], va))
        self.assertEqual(insn.mnemonic, 'call')
        self.assertEqual(insn.operands[0].type, X86_OP_IMM)
        self.assertEqual(insn.operands[0].imm, target)

    def indirect_slot(self, va, target):
        insn = next(MD.disasm(saved_bytes(va, 7)[0], va))
        self.assertIn(insn.mnemonic, ('call', 'jmp'))
        operand = insn.operands[0]
        self.assertEqual(operand.type, X86_OP_MEM)
        self.assertEqual(operand.mem.base, X86_REG_RIP)
        self.assertEqual(insn.address + insn.size + operand.mem.disp, target)

    def test_original_artifact_hashes_and_bounded_windows(self):
        for path, expected in EXPECTED.items():
            self.assertEqual(sha_file(path), expected, str(path))
        self.assertLess(sum(end - begin for begin, end in WINDOWS.values()), 2048)

    def test_primary_embedded_wrapper_to_raw_driver_assignment(self):
        self.exact(0x1D506EF, '4d8d7e50')  # r15 = NetSystem + 0x50
        self.exact(0x1D5071F, '488d055a79ad03488906')
        self.exact(0x1D50729, '488d05d079ad0348894640')
        self.exact(0x1D50771, '498d5f38488933')  # [primary+0x38] = driver

    def test_original_driver_vtable_connect_and_receive(self):
        table = PE.get_data(0x5828080 - BASE, 0x30)
        self.assertEqual(struct.unpack_from('<Q', table, 8)[0], 0x3D35150)
        self.assertEqual(struct.unpack_from('<Q', table, 0x28)[0], 0x3D353B0)

    def test_created_handle_low32_reaches_raw_and_driver(self):
        self.direct_call(0x3D351AF, 0x47DA0B0)
        self.exact(0x3D351B4, '488bd883f8ff')  # preserve handle, reject low32 -1
        self.exact(0x3D351F9, '8bd3488bc8')  # ctor edx = handle low32
        self.direct_call(0x3D351FE, 0x38E7CE0)
        self.exact(0x38E7CF6, '8911')  # dword [RawSocket] = edx
        self.exact(0x3D3520B, '49897f48')
        self.exact(0x3D353C5, '488b4948')
        self.direct_call(0x3D353CC, 0x38E7F40)

    def test_direct_helper_preserves_created_handle_through_connect(self):
        self.direct_call(0x47DA15D, 0x47DA520)
        self.exact(0x47DA162, '488bd84883f8ff')
        self.exact(0x47DA1A3, '488bcb')
        self.direct_call(0x47DA1A6, 0x40AFDA0)
        self.exact(0x47DA1AB, '85c07805488bc3eb0f')
        self.indirect_slot(0x40AFDC2, 0x4EB1B10)

    def test_tcp_factory_branch_to_socket_ordinal(self):
        jump_table, _ = CAPTURED['socket_factory_jump_table']
        self.assertEqual(BASE + struct.unpack_from('<I', jump_table)[0], 0x47DA551)
        self.exact(0x47DA551, '4883c428e9c6598dff')
        self.exact(0x40AFF20, '4533c0418d50018d4a01')  # socket(2, 1, 0)
        self.indirect_slot(0x40AFF2A, 0x4EB1AD0)

    def test_raw_recv_sign_extends_but_select_zero_extends_same_field(self):
        self.exact(0x38E7DB6, '486309')  # rcx = sign_extend_i32(R[0])
        self.indirect_slot(0x38E7DC5, 0x4EB1AF0)
        self.exact(0x38E7F5E, '8b01')  # eax load zero-extends rax
        self.exact(0x38E7F63, '4889442438')
        self.indirect_slot(0x38E7F7B, 0x4EB1AE0)
        self.direct_call(0x38E7F88, 0x38E7DA0)
        for slot, ordinal in ((0x4EB1AD0, 23), (0x4EB1B10, 4),
                              (0x4EB1AE0, 18), (0x4EB1AF0, 16)):
            self.assertEqual(struct.unpack('<Q', PE.get_data(slot - BASE, 8))[0],
                             (1 << 63) | ordinal)

    def test_existing_reader_and_hook_contracts_remain_separate(self):
        queue = SOURCES[SOURCE_PATHS[1]].decode('utf-8')
        for fragment in ('r = q(d + 0x48)', "'socket_fd': i(r)",
                         "d = q(s + 0x38)", "'main': socket(n + 0x50, expected_raw)"):
            self.assertTrue(fragment in queue, fragment)
        hook = SOURCES['analysis/codex_takeover/native_local_server.py'].decode('utf-8')
        for fragment in ('native_connection_endpoint', 'native_connection_confirmed',
                         'native_connection_closed', 'Socket.localAddress',
                         'Socket.peerAddress', 'sequence:++endpointSequence'):
            self.assertTrue(fragment in hook, fragment)
        for name, original in SOURCES.items():
            self.assertEqual((WORKSPACE / name).read_bytes(), original, name)


def evidence(result, elapsed):
    windows = []
    for name, (begin, end) in WINDOWS.items():
        raw, offset = CAPTURED[name]
        item = dict(id=name, begin=hex(begin), end_exclusive=hex(end),
                    dump_offset=hex(offset), size=len(raw), raw_hex=raw.hex(),
                    sha256=hashlib.sha256(raw).hexdigest())
        if name != 'socket_factory_jump_table':
            item['disassembly'] = [f'{i.address:#x}: {i.mnemonic} {i.op_str}'
                                   for i in MD.disasm(raw, begin)]
        windows.append(item)
    metadata = []
    for name, va, size in [('driver_vtable', 0x5828080, 0x30),
                           ('winsock_ordinal_thunks', 0x4EB1AC8, 0x50)]:
        raw = PE.get_data(va - BASE, size)
        metadata.append(dict(id=name, va=hex(va), size=size,
                             file_offset=hex(PE.get_offset_from_rva(va - BASE)),
                             raw_hex=raw.hex(), sha256=hashlib.sha256(raw).hexdigest()))
    return dict(
        schema='vip-primary-socket-phase8-v1', date='2026-11-27',
        decision='static_mapping_proved_for_raw_driver_no_missing_direct_function_on_this_edge',
        scope='Only primary wrapper -> raw driver -> RawSocket -> socket handle; saved artifacts only.',
        artifacts=[dict(path=str(p.relative_to(WORKSPACE)), sha256=sha_file(p),
                        size=p.stat().st_size) for p in EXPECTED],
        selected_sources=[dict(path=name, size=len(raw), sha256=hashlib.sha256(raw).hexdigest())
                          for name, raw in SOURCES.items()],
        windows=windows, metadata=metadata,
        mapping=dict(
            root='N = *rebase(0x67efa28); S = N + 0x50 (primary, not +0x168 secondary)',
            net_guards=['[N] == rebase(0x54ec188)', '[N+8] == rebase(0x54ec1e0)'],
            wrapper_guards=['[S] == rebase(0x57aee30)', '[S+8] == rebase(0x57aee20)'],
            driver='D = ptr[S+0x38]',
            driver_guards=['[D] == rebase(0x5828080)', '[D+0x40] == rebase(0x5828100)'],
            raw='R = ptr[D+0x48]; RawSocket has no vtable',
            raw_handle='signed_i32[R+0]; NOT ptr[R+0]',
            creation='0x3d351af -> 0x47da0b0 -> 0x47da520; result RAX preserved; ctor stores low32 at R+0; R saved at D+0x48',
            socket_call='TCP branch 0x47da551 -> 0x40aff20 -> slot0x4eb1ad0 ordinal23, socket(2,1,0)',
            connect_call='0x47da1a6 -> 0x40afda0 -> slot0x4eb1b10 ordinal4, using same created handle',
            recv_call='0x38e7db6 sign-extends i32[R]; 0x38e7dc5 calls slot0x4eb1af0 ordinal16',
            select_call='0x38e7f5e zero-extends u32[R] into 64-bit fd_set entry; slot0x4eb1ae0 ordinal18',
            import_qualification='Original PE ordinal thunks plus existing saved recv/select audit establish static Winsock contract. Protected PE active import directory only names wuxia_client_dx12Base.dll; no current loaded IAT target/export revalidation performed.',
            startup_capacity_repair='Changes inline buffers after R+4; existing reader still uses R+0, D+0x48 and S+0x38. Report verifies original saved bytes, not a running patched image.',
        ),
        minimum_observer_contract=[
            'Read and repeat N/S/D/R, all vtable guards, connection_state and R+0 within one exact process/source token.',
            'For unambiguous current hook matching require 0 <= signed_i32[R] <= 0x7fffffff; -1 invalid; high-bit patterns have differing recv/select extension, remain unknown without extra evidence.',
            'Match numeric handle against nonce-confirmed native_connection_confirmed.socket AND its source token/PID/sequence/local+peer tuple/actual accepted connection. Socket number alone is not a generation.',
            'Re-read mapping after confirmation and at actual successful consume observation; reject replaced pointers, changed handle, close, detach, reconnect or actor change. Do not substitute historical constructor order or ready input.',
            'A future running observer must validate its build/instruction guards and actual loaded Winsock IAT identity. No current process/handle was sampled here.',
        ],
        remaining_outside_this_edge=[
            'Actual successful VIP36 and primary time-calibration consume events, tied to same verified endpoint generation and full64-bit current actor RID, still need observer/receiver integration.',
            'Static pointer mapping alone does not set VIP/clock ready or populate purchase_context; keep native_vip_0_required until genuine observations exist.',
        ],
        operations=dict(new_rea_sessions=0, game_started=False, process_attached=False,
                        live_memory_reads=0, native_calls=0, production_changes=0,
                        repeated_vip_clock_32_windows=False, agent_closed=False),
        verification=dict(tests=result.testsRun, failures=len(result.failures),
                          errors=len(result.errors), exit_code=0 if result.wasSuccessful() else 1,
                          elapsed_seconds=round(elapsed, 3),
                          saved_window_count=len(windows),
                          saved_window_bytes=sum(w['size'] for w in windows),
                          selected_source_bytes_stable=all(
                              (WORKSPACE / name).read_bytes() == raw
                              for name, raw in SOURCES.items()),
                          kind='Exact saved-byte, Capstone operand, PE ordinal/vtable and source contract checks; not live integration.'),
    )


def main():
    output = io.StringIO()
    started = time.monotonic()
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(
        unittest.defaultTestLoader.loadTestsFromTestCase(Phase8StaticEdgeTests))
    elapsed = time.monotonic() - started
    report = evidence(result, elapsed)
    STEM.with_suffix('.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    log = output.getvalue()
    STEM.with_suffix('.log').write_text(log, encoding='utf-8')
    print(log, end='')
    print(json.dumps(report['verification'], ensure_ascii=False))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
