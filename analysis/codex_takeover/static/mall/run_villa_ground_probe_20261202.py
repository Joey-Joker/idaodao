"""隔离客户端核实原0xF同步能否修复别业持续未落地。"""
import argparse
import json
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
import run_villa_client_verify_20261128 as verify


def main(supervisor_pid, merge_batch_probe=False, merged_consumption_probe=False, position_correction_probe=False):
    import native_gameplay as gameplay
    import native_autoselect_selection as selection
    import npc_terrain
    import offline_prototype
    from housing_villa_catalog import MAP
    from static.travel.position_correction import build_physical_correction

    read_selection = selection.read_selection
    selection.read_selection = lambda root: read_selection(verify.QA)
    original_hook = npc_terrain.build_hook
    trace = (HERE/'static/travel/trace_position_correction.js').read_text(encoding='utf-8')
    math_observer = Path(__file__).with_name('villa_native_math_observer_20261202.js').read_text(encoding='utf-8')
    math_samples = Path(__file__).with_name('villa_native_math_samples_20261202.js').read_text(encoding='utf-8')
    cache_observer = Path(__file__).with_name('villa_cache_lifecycle_observer_20261202.js').read_text(encoding='utf-8')
    batch_probe = Path(__file__).with_name('villa_native_edit_matrix_20261202.js').read_text(encoding='utf-8')
    consumption_observer = (Path(__file__).with_name('villa_merged_consumption_observer_20261202.js')
                            .read_text(encoding='utf-8') if merged_consumption_probe else '')
    controller_observer = (Path(__file__).with_name('villa_ground_controller_observer_20261202.js')
                           .read_text(encoding='utf-8') if merged_consumption_probe else '')
    merge_fixture = None
    if merged_consumption_probe:
        from hashlib import sha256

        data = Path(__file__).with_name('villa_native_edit_matrix_contract_20261202.json').read_bytes()
        if sha256(data).hexdigest() != '36584e64c84baca551cc4649974948e1840207581be03a984ee9dde48761635e':
            raise ValueError('保留原DX12融合矩阵身份变化')
        merge_fixture = json.loads(data)['result']
    binding = json.loads(Path(__file__).with_name('villa_math_binding_contract_20261202.json').read_bytes())
    calls = [(int(row['current_call_site'], 16), int(row['current_slot'], 16),
              row['inferred_export_names'][0]) for row in binding['import_correspondence']]
    calls.extend(((0x2E228DC, 0x4EB1EC0, 'acosf'), (0x2E2290C, 0x4EB1F08, 'roundf'),
                  (0x2E22940, 0x4EB1F08, 'roundf')))
    dump = Path(binding['identity']['current_historical_dump'])
    regions = json.loads(dump.with_suffix('.map.json').read_text(encoding='utf-8'))['regions']
    config = []
    with dump.open('rb') as source:
        for site, slot, name in calls:
            address = site
            guards = []
            while True:
                region = next(row for row in regions
                              if row['va'] <= address and address+6 <= row['va']+row['size'])
                source.seek(region['off']+address-region['va'])
                code = source.read(6)
                if code[0] == 0xE8 and address == site:
                    guards.append(dict(site=address, bytes=code[:5].hex()))
                    address += 5+struct.unpack_from('<i', code, 1)[0]
                    continue
                if code[:2] not in (b'\xff\x15', b'\xff\x25'):
                    raise ValueError(f'非原间接数学调用或跳板: {address:#x} {code.hex()}')
                actual_slot = address+6+struct.unpack_from('<i', code, 2)[0]
                if actual_slot != slot:
                    raise ValueError(f'数学IAT槽与原证据不符: {site:#x} {actual_slot:#x} != {slot:#x}')
                guards.append(dict(site=address, bytes=code.hex()))
                break
            config.append(dict(site=site, slot=slot, expected=name, guards=guards))
        batches = []
        for site, name in ((0x2E26110, 'dispatcher'), (0x2E23970, 'add'),
                           (0x2E23C00, 'delete'), (0x2E24390, 'modify')):
            region = next(row for row in regions
                          if row['va'] <= site and site+16 <= row['va']+row['size'])
            source.seek(region['off']+site-region['va'])
            batches.append(dict(site=site, name=name, bytes=source.read(16).hex()))
        probe_guards = []
        for site in (0x1AB6A10, 0x36D5290, 0x2E26110, 0x2E22560, 0x2E223C0,
                     0x2E23970, 0x2E22990, 0x2E25B00, 0x2E4CAF0, 0x36D95FD,
                     0x2E2B9F0, 0x2E2BBB0, 0x2E2CA00, 0x2E2BD70, 0x2E2BF20, 0x2E2B950,
                     0x36D9EB0, 0x2E223A0):
            region = next(row for row in regions
                          if row['va'] <= site and site+16 <= row['va']+row['size'])
            source.seek(region['off']+site-region['va'])
            probe_guards.append(dict(site=site, bytes=source.read(16).hex()))
        cache_guards = []
        for site in (0x36D9EB0, 0x2994DE0, 0x3683E50):
            region = next(row for row in regions
                          if row['va'] <= site and site+16 <= row['va']+row['size'])
            source.seek(region['off']+site-region['va'])
            cache_guards.append(dict(site=site, bytes=source.read(16).hex()))
        consumption_guards = []
        for site in (0x36D5290, 0x36D4630, 0x36D497D, 0x36D4BBD):
            region = next(row for row in regions
                          if row['va'] <= site and site+16 <= row['va']+row['size'])
            source.seek(region['off']+site-region['va'])
            consumption_guards.append(dict(site=site, bytes=source.read(16).hex()))
        controller_guards = []
        for site in (0x1A34500, 0x1D156D3, 0x36EB0C0, 0x1A29DB0, 0x36EC0E0, 0x36EC176, 0x36EC3BB):
            region = next(row for row in regions
                          if row['va'] <= site and site+16 <= row['va']+row['size'])
            source.seek(region['off']+site-region['va'])
            controller_guards.append(dict(site=site, bytes=source.read(16).hex()))
    math_observer = ('globalThis.VILLA_MATH_CALLS='+json.dumps(config)+';\n'
                     'globalThis.VILLA_MERGE_ENTRIES='+json.dumps(batches)+';\n'+math_observer)
    batch_probe = ('globalThis.VILLA_MERGE_PROBE_GUARDS='+json.dumps(probe_guards)+';\n'+batch_probe
                   if merge_batch_probe else '')
    cache_observer = ('globalThis.VILLA_CACHE_LIFECYCLE_GUARDS='+json.dumps(cache_guards)+';\n'
                      +cache_observer)
    if merged_consumption_probe:
        consumption_observer = ('globalThis.VILLA_MERGED_CONSUMPTION_GUARDS='
                                +json.dumps(consumption_guards)+';\n'+consumption_observer)
        controller_observer = ('globalThis.VILLA_GROUND_CONTROLLER_GUARDS='
                               +json.dumps(controller_guards)+';\n'+controller_observer)
    verify.prepare(template=801)
    install = r'''
(() => {
  const base = Process.getModuleByName('WuXia_Client_dx12.exe').base;
  const at = va => base.add(va-0x400000);
  const bytes = p => Array.from(new Uint8Array(p.readByteArray(16)),
    b => b.toString(16).padStart(2, '0')).join('');
  const started = Date.now();
  const timer = setInterval(() => {
    if (POSITION_CORRECTION_GUARDS.every(row => bytes(at(row.va)) === row.bytes)) {
      clearInterval(timer);
      installPositionCorrectionTrace({seconds: 120, maxEvents: 160});
    } else if (Date.now()-started > 120000) {
      clearInterval(timer);
      send({kind: 'position_correction_trace_rejected', reason: 'code guard timeout'});
    }
  }, 500);
})();
'''
    npc_terrain.build_hook = lambda: (original_hook()+'\n'+trace+'\n'+install+'\n'+math_observer
                                    +'\n'+math_samples+'\n'+batch_probe+'\n'+cache_observer
                                    +'\n'+consumption_observer+'\n'+controller_observer)
    original_factory = gameplay.create_handlers
    observations = []

    def factory(candidate, emit, **kwargs):
        def observed(kind, **fields):
            emit(kind, **fields)
            if kind.startswith('travel_ground_'):
                observations.append(dict(kind=kind, **fields))

        handlers = original_factory(candidate, observed, **kwargs)
        session = handlers[0]
        original_poll = session.iter_replies
        sent = False

        def replies():
            nonlocal sent
            yield from original_poll()
            travel = session.travel
            if (position_correction_probe and not sent and travel is not None and travel.location['map_id'] == MAP
                    and travel.ground is not None and
                    (merged_consumption_probe or travel.ground_pending and travel.correction_at is not None)):
                ground = travel.ground
                packet = build_physical_correction(travel.actor, ground['x'], ground['y'],
                                                   int(ground['physical_z']), travel.location['layer'])
                sent = True
                row = dict(kind='villa_ground_probe_sent', scene=travel.scene, ground=ground,
                           already_grounded=not travel.ground_pending)
                observations.append(row)
                emit('villa_ground_probe_sent', scene=travel.scene, ground=ground,
                     already_grounded=not travel.ground_pending)
                yield packet

        session.iter_replies = replies
        return handlers

    gameplay.create_handlers = factory
    try:
        report = verify.native_probe(offline_prototype, auto_enter=True, exercise=True,
                                     seconds=180, supervisor_pid=supervisor_pid, template=801, mask=3,
                                     edit_count=3 if merge_batch_probe or merged_consumption_probe else 1,
                                     merge_fixture=merge_fixture)
        if not all(report[key] for key in ('native_scene_synced', 'native_player_grounded',
                                           'native_return_loaded')):
            raise SystemExit('隔离别业场景、落地或返回验收未通过')
    finally:
        gameplay.create_handlers = original_factory
        npc_terrain.build_hook = original_hook
        (verify.QA/'ground_probe.json').write_text(
            json.dumps(observations, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supervisor-pid', type=int, required=True)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--merge-batch-probe', action='store_true', help='额外执行临时原生融合动作，仅用于隔离调查')
    modes.add_argument('--merged-consumption-probe', action='store_true', help='保留原生结果经响应同步并读取客户端实体')
    parser.add_argument('--position-correction-probe', action='store_true', help='额外测试原0xF候选；已证类型218门控拒绝，不用于正式修复')
    args = parser.parse_args()
    main(args.supervisor_pid, args.merge_batch_probe, args.merged_consumption_probe, args.position_correction_probe)
