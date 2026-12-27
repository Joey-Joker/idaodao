"""Guarded startup-only RawSocket 1 MiB capacity + ListenServer UI slot tick hooks for WeGame 2026-12-23 DX12 build.

Zero disk modifications. Verifies every expected decrypted machine-code byte sequence
before patching in-memory, and reads back every patched instruction to confirm integrity.
"""
import ctypes
import json
import time
from pathlib import Path

MANIFEST = Path(__file__).resolve().parent / 'wegame_1223_patches.json'
WEGAME_20261223_EXE = 'ae1ffae2f4baab14b6da011cfde4327e0d909f9c930290f68ef26e3344ea8214'


def load_manifest():
    doc = json.loads(MANIFEST.read_text(encoding='utf-8'))
    if doc.get('exe_sha256') != WEGAME_20261223_EXE:
        raise RuntimeError('Unsupported WeGame 12-23 patch manifest')
    if doc.get('capacity_before') != 0x20000 or doc.get('capacity_after') != 0x100000:
        raise RuntimeError('Unexpected RawSocket capacity in manifest')
    end = 0
    for p in doc['patches']:
        before = bytes.fromhex(p['expected_hex'])
        after = bytes.fromhex(p['replacement_hex'])
        if p['va'] < end or not 1 <= len(before) == len(after) <= 15:
            raise RuntimeError(f"Overlapping or resized instruction at 0x{p['va']:x}")
        end = p['va'] + len(before)
    return doc


def build_hook():
    doc = load_manifest()
    patches = [dict(va=p['va'], expected_hex=p['expected_hex'], replacement_hex=p['replacement_hex']) for p in doc['patches']]
    ui = doc['ui_tick']
    tick64 = ctypes.WinDLL('kernel32', use_last_error=True).GetTickCount64
    tick64.argtypes = []
    tick64.restype = ctypes.c_uint64
    clock_offset = int(time.time()) - int(tick64() // 1000)
    source = r'''(() => {
const base = Process.getModuleByName('WuXia_Client_dx12.exe').base;
const at = v => base.add(v - 0x400000);
const hex = s => Uint8Array.from(s.match(/../g), v => parseInt(v, 16));
const equal = (p, s) => {
  try {
    const a = new Uint8Array(p.readByteArray(s.length / 2));
    const b = hex(s);
    return a.length === b.length && a.every((v, i) => v === b[i]);
  } catch (_) {
    return false;
  }
};

// 1. Guarded RawSocket 1 MiB inline capacity expansion + header remainder bugfix (44 patches)
const rawPatches = RAW_PATCHES_JSON;
let rawAttempts = 0, rawPatched = false, oldCtorSeen = false, ctorCount = 0;
const terminateSelf = new NativeFunction(
  Process.getModuleByName('kernel32.dll').getExportByName('TerminateProcess'),
  'int', ['pointer', 'uint']
);
function failRaw(reason) {
  send({ kind: 'failed', error: 'WeGame 12-23 RawSocket repair: ' + reason });
  terminateSelf(ptr(-1), 0xc0de00b1);
}
function applyRawPatches() {
  if (rawPatched) return;
  if (oldCtorSeen) { failRaw('Existing old-layout RawSocket constructed before patch'); return; }
  try {
    for (const p of rawPatches) {
      if (!equal(at(p.va), p.expected_hex)) {
        throw Error('Code guard mismatch at 0x' + p.va.toString(16));
      }
    }
    for (const p of rawPatches) {
      const data = hex(p.replacement_hex);
      Memory.patchCode(at(p.va), data.length, q => q.writeByteArray(data));
    }
    for (const p of rawPatches) {
      if (!equal(at(p.va), p.replacement_hex)) {
        throw Error('Patch readback mismatch at 0x' + p.va.toString(16));
      }
    }
    rawPatched = true;
    send({
      kind: 'raw_capacity_repair_ready',
      build: 'wegame_20261223',
      capacity: 0x100000,
      patches: rawPatches.length
    });
  } catch (e) {
    failRaw(String(e));
  }
}
function armRaw() {
  try {
    // Check decrypted prologues of client connect (0x4f6cf40) and RawSocket::ctor (0x4fbd480)
    const okConnect = equal(at(0x4f6cf40), '5556574883ec70488d6c247048c745f8');
    const okCtor = equal(at(0x4fbd480), '55564883ec38488d6c243048c74500fe');
    if (!okConnect || !okCtor) {
      if (++rawAttempts < 600) { setTimeout(armRaw, 100); return; }
      failRaw('Unpacked RawSocket signatures did not become available');
      return;
    }
    // Patch immediately once decrypted, before either client connect or ListenServer accept allocates RawSocket
    applyRawPatches();
    Interceptor.attach(at(0x4fbd480), {
      onEnter() {
        if (!rawPatched) oldCtorSeen = true;
        else if (++ctorCount <= 2) {
          send({ kind: 'raw_capacity_connection_constructed', build: 'wegame_20261223', capacity: 0x100000, object: String(this.context.rcx) });
        }
      }
    });
    send({ kind: 'raw_capacity_repair_armed', build: 'wegame_20261223' });
  } catch (e) {
    failRaw(String(e));
  }
}
armRaw();

// 2. Guarded ListenServer UI slot tick repair (0x00879f5b: nop out `or cl, [rax+0x50]` so UISlotManager::Tick runs)
const uiSpec = UI_TICK_JSON;
let uiAttempts = 0;
function armUiTick() {
  try {
    if (!equal(at(uiSpec.guard_va), uiSpec.guard_hex)) {
      if (++uiAttempts < 900) { setTimeout(armUiTick, 100); return; }
      send({ kind: 'ui_repair_failed', build: 'wegame_20261223', reason: 'UI tick guard signature unavailable' });
      return;
    }
    const rep = hex(uiSpec.replacement_hex);
    Memory.patchCode(at(uiSpec.patch_va), rep.length, q => q.writeByteArray(rep));
    if (!equal(at(uiSpec.patch_va), uiSpec.replacement_hex)) {
      send({ kind: 'ui_repair_failed', build: 'wegame_20261223', reason: 'UI tick patch readback mismatch' });
      return;
    }
    // Hook UISlotManager::Tick (0x0164ca00) to drive the main-thread terrain, pose, and network clock init
    const tickVa = 0x0164ca00;
    const clockOffsetSeconds = CLOCK_OFFSET_SECONDS;
    let clockCompleted = null;
    let terrainTickHooked = false;
    function ensureNetworkClock() {
      try {
        const holder = at(0x07687990).readPointer();
        if (holder.isNull()) { clockCompleted = null; return; }
        if (clockCompleted !== null && holder.equals(clockCompleted)) return;
        if (!equal(at(0x006b7512), '488b057704fd06488bb000010000ff15caa84605')) return;
        const current = holder.add(0x100).readS64();
        if (current.toString() !== '0') {
          clockCompleted = holder;
          send({ kind: 'offline_network_clock_preserved', build: 'wegame_20261223', network: String(holder), offset_seconds: current.toString() });
          return;
        }
        holder.add(0x100).writeS64(clockOffsetSeconds);
        clockCompleted = holder;
        send({ kind: 'offline_network_clock_initialized', build: 'wegame_20261223', network: String(holder), offset_seconds: clockOffsetSeconds });
      } catch (e) {
        send({ kind: 'offline_network_clock_error', build: 'wegame_20261223', error: String(e) });
      }
    }
    if (equal(at(tickVa), '5541574156415541545657534881ecf8')) {
      Interceptor.attach(at(tickVa), {
        onLeave() {
          ensureNetworkClock();
          if (typeof globalThis.__offlineNpcTerrainTick === 'function') {
            globalThis.__offlineNpcTerrainTick();
          }
        }
      });
      terrainTickHooked = true;
    }
    send({
      kind: 'listen_ui_tick_repair_ready',
      build: 'wegame_20261223',
      patch_va: '0x' + uiSpec.patch_va.toString(16),
      terrain_tick_hooked: terrainTickHooked
    });
  } catch (e) {
    send({ kind: 'ui_repair_failed', build: 'wegame_20261223', reason: String(e) });
  }
}
setTimeout(armUiTick, 500);
})();'''
    terrain_js = (MANIFEST.parent / 'static' / 'npc' / 'terrain_bridge_1223.js').read_text(encoding='utf-8')
    return (source
            .replace('RAW_PATCHES_JSON', json.dumps(patches, separators=(',', ':')))
            .replace('UI_TICK_JSON', json.dumps(ui, separators=(',', ':')))
            .replace('CLOCK_OFFSET_SECONDS', str(clock_offset))
            + '\n' + terrain_js)
