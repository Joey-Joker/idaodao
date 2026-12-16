"""隔离角色验证完整原EnterVilla建立缓存并由原切图流程退出。"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import time

HERE = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(HERE))
import run_villa_client_verify_20261128 as verify


def main(supervisor_pid, deferred_ui=False, preview_entry=False, native_input=False, physical_input=False,
         preview_warehouse=False):
    import native_autoselect_selection as selection
    import npc_terrain
    import offline_prototype
    from static import current_listen_static as native

    verify.prepare(template=801)
    observer = Path(__file__).with_name('villa_ui_lifecycle_probe_20261203.js')
    guards = [dict(site=va, bytes=native.rd(va, 16).hex()) for va in
              (0x1C2D670, 0x3683E50, 0x3684670, 0x36D9EB0, 0x2E2B950, 0x3702B60, 0x3702B40)]
    if native_input and not (preview_entry and deferred_ui):
        raise ValueError('原输入QA必须使用原延迟编辑入口及预览选择')
    input_files, input_guards, startup_files = [], [], []
    if native_input:
        input_files = [Path(__file__).with_name(name) for name in (
            'villa_native_input_probe_20261203.js', 'inspect_villa_native_input_20261203.py',
            'villa_native_input_contract_20261203.json',
            'verify_villa_frida_nested_observation_20261203.py',
            'villa_frida_nested_observation_20261203.json')]
        input_contract = json.loads(input_files[2].read_bytes())
        observer_check = json.loads(input_files[4].read_bytes())
        assert observer_check['probe']['sha256'] == sha256(input_files[0].read_bytes()).hexdigest()
        assert observer_check['producer']['sha256'] == sha256(input_files[3].read_bytes()).hexdigest()
        input_guards = [dict(site=int(site, 16), bytes=native.rd(int(site, 16), 16).hex())
                        for site in input_contract['guard_addresses']]
        if physical_input:
            input_files = [Path(__file__).with_name('villa_physical_input_observer_20261203.js'), input_files[2],
                           Path(__file__).with_name('villa_window_input_check_20261203.py')]
        startup_files = [Path(__file__).with_name(name) for name in (
            'villa_startup_observer_20261203.js', 'verify_villa_startup_observer_20261203.py',
            'villa_startup_observer_check_20261203.json')]
        startup_check = json.loads(startup_files[2].read_bytes())
        assert startup_check['probe']['sha256'] == sha256(startup_files[0].read_bytes()).hexdigest()
        assert startup_check['producer']['sha256'] == sha256(startup_files[1].read_bytes()).hexdigest()
    preview_files, preview_guards, preview_arguments = [], [], []
    if preview_entry:
        from housing_villa_catalog import furniture
        preview_files = [Path(__file__).with_name(name) for name in (
            'villa_preview_entry_probe_20261203.js', 'inspect_villa_preview_entry_20261203.py',
            'villa_preview_entry_contract_20261203.json')]
        contract = json.loads(preview_files[2].read_bytes())
        preview_guards = [dict(site=int(site, 16), bytes=native.rd(int(site, 16), 16).hex())
                          for site in contract['guard_addresses']]
        preview_arguments = [801, int(furniture()[801]['initFengshuiValue']), 0, 2]
        if native_input or preview_warehouse:
            # 现有72C0仓库记录的风水槽为0；原key类型0才查询仓库数量。
            preview_arguments = [801, 0, 0, 0]
    original_selection, original_hook = selection.read_selection, npc_terrain.build_hook
    frozen = HERE/'backups/villa_ui_lifecycle_20261203'/str(time.time_ns())
    frozen.mkdir(parents=True)
    manifest = []
    for path in (Path(__file__), observer, Path(verify.__file__),
            Path(__file__).with_name('run_villa_ui_lifecycle_admin_20261203.ps1'),
            Path(__file__).with_name('villa_native_observer_20261128.js'),
            Path(__file__).with_name('villa_ui_lifecycle_contract_20261203.json'),
            HERE/'npc_terrain.py', HERE/'static/npc/terrain_bridge.js', HERE/'native_travel.py',
            HERE/'native_local_server.py', HERE/'career_session.py', HERE/'housing_villa_scene.py',
            Path(__file__).with_name('inspect_villa_ui_lifecycle_20261203.py'),
            Path(__file__).with_name('inspect_villa_ui_sessions_20261203.py'),
            HERE/'housing_villa_catalog.py', *preview_files, *input_files, *startup_files):
        relative = path.relative_to(HERE)
        destination = frozen/relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)
        manifest.append(dict(path=str(path), frozen=str(destination), sha256=sha256(destination.read_bytes()).hexdigest()))
    (frozen/'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    selection.read_selection = lambda root: original_selection(verify.QA)
    script = ('globalThis.VILLA_UI_LIFECYCLE_GUARDS='+json.dumps(guards)+';\n'
              'globalThis.VILLA_UI_LIFECYCLE_DEFERRED='+json.dumps(deferred_ui)+';\n'
              +observer.read_text(encoding='utf-8'))
    if preview_entry:
        script += ('\nglobalThis.VILLA_PREVIEW_GUARDS='+json.dumps(preview_guards)+';\n'
                   'globalThis.VILLA_PREVIEW_ARGUMENTS='+json.dumps(preview_arguments)+';\n'
                   +preview_files[0].read_text(encoding='utf-8'))
    if native_input:
        script += ('\nglobalThis.VILLA_INPUT_GUARDS='+json.dumps(input_guards)+';\n'
                   +input_files[0].read_text(encoding='utf-8'))
        script += '\n'+startup_files[0].read_text(encoding='utf-8')
    npc_terrain.build_hook = lambda: original_hook()+'\n'+script
    started = time.time()
    input_finish = verify.QA/('physical_input.'+str(time.time_ns())+'.finish') if physical_input else None
    if input_finish is not None:
        print(json.dumps(dict(physical_input_finish=str(input_finish))), flush=True)
    try:
        report = verify.native_probe(offline_prototype, auto_enter=True, exercise=True,
            seconds=900 if physical_input else 300 if native_input else 180, supervisor_pid=supervisor_pid,
            template=801, mask=3, native_input=native_input, input_finish=input_finish)
    finally:
        selection.read_selection, npc_terrain.build_hook = original_selection, original_hook
        sessions = [json.loads(path.read_bytes()) for path in offline_prototype.session_paths()]
        owned = [row for row in sessions if row['owner']['pid'] == os.getpid() and row['started'] >= started]
        if len(owned) == 1:
            root = HERE/'offline_sessions'/owned[0]['token']
            shutil.copyfile(verify.QA/'native_verification.json', root.with_suffix('.villa_verification.json'))
            (root.with_suffix('.ui_lifecycle.json')).write_text(json.dumps(dict(
                session=owned[0]['token'], runtime=str(frozen), manifest=manifest, guards=guards,
                direct_cache_initialize_called=False, deferred_ui=deferred_ui,
                preview_entry=preview_entry, preview_arguments=preview_arguments, preview_warehouse=preview_warehouse,
                preview_guards=preview_guards, native_input=native_input, input_guards=input_guards,
                physical_input=physical_input, input_finish=str(input_finish) if input_finish else None,
                startup_observation_delays_ms=[20000,45000] if native_input else []),
                ensure_ascii=False, indent=2), encoding='utf-8')
            print(json.dumps(dict(ui_lifecycle_session=owned[0]['token'], runtime=str(frozen))), flush=True)
    if not all(report[key] for key in ('native_scene_synced', 'native_player_grounded', 'native_return_loaded')):
        raise SystemExit('隔离别业场景、落地或返回验收未通过')
    if len(owned) != 1:
        raise SystemExit('隔离UI会话身份不唯一')
    hook = [json.loads(line) for line in root.with_suffix('.hook.jsonl').read_text(encoding='utf-8').splitlines()]
    entries = [row['payload'] for row in hook if row.get('type') == 'send'
               and row['payload'].get('kind') == 'villa_native_editor_lifecycle']
    exits = [row['payload'] for row in hook if row.get('type') == 'send'
             and row['payload'].get('kind') == 'villa_native_editor_exit_observed']
    if len(entries) != 1 or not entries[0]['completed'] or not exits:
        raise SystemExit('原编辑入口、缓存或自然退出验收未通过')
    if preview_entry:
        previews = [row['payload'] for row in hook if row.get('type') == 'send'
                    and row['payload'].get('kind') == 'villa_native_preview_entry']
        if len(previews) != 1 or not previews[0]['completed'] or not previews[0]['caller_variant_released']:
            raise SystemExit('原预览事件调用或调用方参数释放未通过')
    if native_input:
        if physical_input:
            from villa_window_input_check_20261203 import validate
            print(json.dumps(dict(window_input_validation=validate(hook, report['native_inputs'])),
                             ensure_ascii=False), flush=True)
            return
        inputs = [row['payload'] for row in hook if row.get('type') == 'send'
                  and row['payload'].get('kind') == 'villa_native_input_attempt']
        if len(inputs) != 1 or not inputs[0]['completed'] or len(report['native_inputs']) != 1:
            raise SystemExit('原左键事件或真实网络提交验收未通过')
        if report['native_inputs'][0]['error'] != 0:
            raise SystemExit('原左键自动建造请求被服务端拒绝')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supervisor-pid', type=int, required=True)
    parser.add_argument('--deferred-ui', action='store_true', help='调用原建造按钮任务，让原延迟回调进入编辑')
    parser.add_argument('--preview-entry', action='store_true', help='隔离QA从原转换后事件入口选择仓库普通墙')
    parser.add_argument('--native-input', action='store_true', help='原AlignMove线程合成原左键事件，等待真实客户端提交')
    parser.add_argument('--physical-input', action='store_true', help='只观察窗口鼠标输入，等待finish标记后清理返回')
    args = parser.parse_args()
    if args.physical_input and not args.native_input:
        parser.error('--physical-input requires --native-input')
    main(args.supervisor_pid, args.deferred_ui, args.preview_entry, args.native_input, args.physical_input)
