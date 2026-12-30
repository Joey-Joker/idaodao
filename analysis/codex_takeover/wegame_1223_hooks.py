"""Guarded startup-only RawSocket 1 MiB capacity + ListenServer UI slot tick hooks for WeGame DX12 builds.

Supports:
- WeGame 2026-12-23 DX12 build (`ae1ffae2...`)
- WeGame 2026-12-28 DX12 build (`e53b766b...`, v2.2.5283.0)
- WeGame 2026-12-29 DX12 build (`2ef09034...`, v2.2.5285.0)

Zero disk modifications. Verifies every expected decrypted machine-code byte sequence
before patching in-memory, and reads back every patched instruction to confirm integrity.
"""
import ctypes
import json
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE / 'wegame_1223_patches.json'
WEGAME_20261223_EXE = 'ae1ffae2f4baab14b6da011cfde4327e0d909f9c930290f68ef26e3344ea8214'
WEGAME_20261228_EXE = 'e53b766b7ba13db13caa1b6a8d12a67fffcdd57aaed798074bbbca34d5d15740'
WEGAME_20261229_EXE = '2ef090346a0a61c90a404449c56caa39aef59fabd4a4f27e3df7dfa3ca32355f'

BUILD_PROFILES = {
    WEGAME_20261223_EXE: {
        'build_tag': 'wegame_20261223',
        'label': 'WeGame 12-23',
        'manifest': HERE / 'wegame_1223_patches.json',
        'terrain_js': HERE / 'static' / 'npc' / 'terrain_bridge_1223.js',
        'connect_va': 0x04f6cf40,
        'connect_sig': '5556574883ec70488d6c247048c745f8',
        'ctor_va': 0x04fbd480,
        'ctor_sig': '55564883ec38488d6c243048c74500fe',
        'tick_va': 0x0164ca00,
        'tick_sig': '5541574156415541545657534881ecf8',
        'clock_holder_va': 0x07687990,
        'clock_site_va': 0x006b7512,
        'clock_site_sig': '488b057704fd06488bb000010000ff15caa84605',
    },
    WEGAME_20261228_EXE: {
        'build_tag': 'wegame_20261228',
        'label': 'WeGame 12-28',
        'manifest': HERE / 'wegame_1228_patches.json',
        'terrain_js': HERE / 'static' / 'npc' / 'terrain_bridge_1228.js',
        'connect_va': 0x04fdcd00,
        'connect_sig': '5556574883ec70488d6c247048c745f8',
        'ctor_va': 0x0502d240,
        'ctor_sig': '55564883ec38488d6c243048c74500fe',
        'tick_va': 0x016d25c0,
        'tick_sig': '5541574156415541545657534881ecf8',
        'clock_holder_va': 0x076d42e8,
        'clock_site_va': 0x005e6fdb,
        'clock_site_sig': '488b0506d30e07488bb000010000ff15412a5b05',
    },
    WEGAME_20261229_EXE: {
        'build_tag': 'wegame_20261229',
        'label': 'WeGame 12-29',
        'manifest': HERE / 'wegame_1229_patches.json',
        'terrain_js': HERE / 'static' / 'npc' / 'terrain_bridge_1229.js',
        'connect_va': 0x04fdceb0,
        'connect_sig': '5556574883ec70488d6c247048c745f8',
        'ctor_va': 0x0502d3f0,
        'ctor_sig': '55564883ec38488d6c243048c74500fe',
        'tick_va': 0x016d2770,
        'tick_sig': '5541574156415541545657534881ecf8',
        'clock_holder_va': 0x076dc9b8,
        'clock_site_va': 0x005e6fdb,
        'clock_site_sig': '488b05d6590f07488bb000010000ff15612a5b05',
    },
}


def load_manifest(exe_sha: str = WEGAME_20261223_EXE):
    sha = (exe_sha or WEGAME_20261223_EXE).lower()
    profile = BUILD_PROFILES.get(sha)
    if profile is None:
        raise RuntimeError(f'Unsupported WeGame build SHA256: {sha}')
    doc = json.loads(profile['manifest'].read_text(encoding='utf-8'))
    if doc.get('exe_sha256') != sha:
        raise RuntimeError(f"Unsupported {profile['label']} patch manifest")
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


def build_hook(exe_sha: str = WEGAME_20261223_EXE):
    sha = (exe_sha or WEGAME_20261223_EXE).lower()
    profile = BUILD_PROFILES.get(sha)
    if profile is None:
        raise RuntimeError(f'Unsupported WeGame build SHA256: {sha}')
    doc = load_manifest(sha)
    patches = [dict(va=p['va'], expected_hex=p['expected_hex'], replacement_hex=p['replacement_hex']) for p in doc['patches']]
    ui = doc['ui_tick']
    cfg = {
        'build_tag': profile['build_tag'],
        'label': profile['label'],
        'connect_va': profile['connect_va'],
        'connect_sig': profile['connect_sig'],
        'ctor_va': profile['ctor_va'],
        'ctor_sig': profile['ctor_sig'],
        'tick_va': profile['tick_va'],
        'tick_sig': profile['tick_sig'],
        'clock_holder_va': profile['clock_holder_va'],
        'clock_site_va': profile['clock_site_va'],
        'clock_site_sig': profile['clock_site_sig'],
    }
    tick64 = ctypes.WinDLL('kernel32', use_last_error=True).GetTickCount64
    tick64.argtypes = []
    tick64.restype = ctypes.c_uint64
    clock_offset = int(time.time()) - int(tick64() // 1000)
    source = r'''(() => {
const cfg = BUILD_CFG_JSON;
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
  send({ kind: 'failed', error: cfg.label + ' RawSocket repair: ' + reason });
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
      build: cfg.build_tag,
      capacity: 0x100000,
      patches: rawPatches.length
    });
  } catch (e) {
    failRaw(String(e));
  }
}
function armRaw() {
  try {
    const okConnect = equal(at(cfg.connect_va), cfg.connect_sig);
    const okCtor = equal(at(cfg.ctor_va), cfg.ctor_sig);
    if (!okConnect || !okCtor) {
      if (++rawAttempts < 600) { setTimeout(armRaw, 100); return; }
      failRaw('Unpacked RawSocket signatures did not become available');
      return;
    }
    // Patch immediately once decrypted, before either client connect or ListenServer accept allocates RawSocket
    applyRawPatches();
    Interceptor.attach(at(cfg.ctor_va), {
      onEnter() {
        if (!rawPatched) oldCtorSeen = true;
        else if (++ctorCount <= 2) {
          send({ kind: 'raw_capacity_connection_constructed', build: cfg.build_tag, capacity: 0x100000, object: String(this.context.rcx) });
        }
      }
    });
    send({ kind: 'raw_capacity_repair_armed', build: cfg.build_tag });
  } catch (e) {
    failRaw(String(e));
  }
}
armRaw();

// 2. Guarded ListenServer UI slot tick repair (nop out `or cl, [rax+0x50]` so UISlotManager::Tick runs)
const uiSpec = UI_TICK_JSON;
let uiAttempts = 0;
function armUiTick() {
  try {
    if (!equal(at(uiSpec.guard_va), uiSpec.guard_hex)) {
      if (++uiAttempts < 900) { setTimeout(armUiTick, 100); return; }
      send({ kind: 'ui_repair_failed', build: cfg.build_tag, reason: 'UI tick guard signature unavailable' });
      return;
    }
    const rep = hex(uiSpec.replacement_hex);
    Memory.patchCode(at(uiSpec.patch_va), rep.length, q => q.writeByteArray(rep));
    if (!equal(at(uiSpec.patch_va), uiSpec.replacement_hex)) {
      send({ kind: 'ui_repair_failed', build: cfg.build_tag, reason: 'UI tick patch readback mismatch' });
      return;
    }
    const clockOffsetSeconds = CLOCK_OFFSET_SECONDS;
    let clockCompleted = null;
    let terrainTickHooked = false;
    function ensureNetworkClock() {
      try {
        const holder = at(cfg.clock_holder_va).readPointer();
        if (holder.isNull()) { clockCompleted = null; return; }
        if (clockCompleted !== null && holder.equals(clockCompleted)) return;
        if (!equal(at(cfg.clock_site_va), cfg.clock_site_sig)) return;
        const current = holder.add(0x100).readS64();
        if (current.toString() !== '0') {
          clockCompleted = holder;
          send({ kind: 'offline_network_clock_preserved', build: cfg.build_tag, network: String(holder), offset_seconds: current.toString() });
          return;
        }
        holder.add(0x100).writeS64(clockOffsetSeconds);
        clockCompleted = holder;
        send({ kind: 'offline_network_clock_initialized', build: cfg.build_tag, network: String(holder), offset_seconds: clockOffsetSeconds });
      } catch (e) {
        send({ kind: 'offline_network_clock_error', build: cfg.build_tag, error: String(e) });
      }
    }
    let tickAttempts = 0;
    function armTerrainTick() {
      try {
        if (terrainTickHooked) return;
        if (!equal(at(cfg.tick_va), cfg.tick_sig)) {
          if (++tickAttempts < 900) { setTimeout(armTerrainTick, 100); return; }
          send({ kind: 'terrain_tick_hook_failed', build: cfg.build_tag, tick_va: '0x' + cfg.tick_va.toString(16) });
          return;
        }
        Interceptor.attach(at(cfg.tick_va), {
          onLeave() {
            ensureNetworkClock();
            if (typeof globalThis.__offlineNpcTerrainTick === 'function') {
              globalThis.__offlineNpcTerrainTick();
            }
          }
        });
        terrainTickHooked = true;
        send({
          kind: 'terrain_tick_hook_ready',
          build: cfg.build_tag,
          tick_va: '0x' + cfg.tick_va.toString(16),
          attempts: tickAttempts
        });
      } catch (e) {
        send({ kind: 'terrain_tick_hook_failed', build: cfg.build_tag, error: String(e) });
      }
    }
    armTerrainTick();
    send({
      kind: 'listen_ui_tick_repair_ready',
      build: cfg.build_tag,
      patch_va: '0x' + uiSpec.patch_va.toString(16),
      terrain_tick_hooked: terrainTickHooked
    });
  } catch (e) {
    send({ kind: 'ui_repair_failed', build: cfg.build_tag, reason: String(e) });
  }
}
setTimeout(armUiTick, 500);
})();'''
    terrain_js = profile['terrain_js'].read_text(encoding='utf-8')
    return (source
            .replace('BUILD_CFG_JSON', json.dumps(cfg, separators=(',', ':')))
            .replace('RAW_PATCHES_JSON', json.dumps(patches, separators=(',', ':')))
            .replace('UI_TICK_JSON', json.dumps(ui, separators=(',', ':')))
            .replace('CLOCK_OFFSET_SECONDS', str(clock_offset))
            + '\n' + terrain_js)
