"""隔离当前客户端完整Modify换根对照；三墙由既有QA事务创建并清理。"""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import sys
import time

HERE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(Path(__file__).resolve().parent))
import run_villa_ui_lifecycle_20261203 as lifecycle
from run_villa_native_root_cache_probe_20261203 import configuration


def main(supervisor_pid,installed_patch=False):
    import npc_terrain
    import offline_prototype as offline
    from static import current_listen_static as native
    config=configuration()
    config['installed_patch']=installed_patch
    if installed_patch:
        root_guard=next(row for row in config['guards'] if row['address']==0x2e21d20)
        value=bytearray.fromhex(root_guard['hex']);value[0x43]=0xeb;root_guard['hex']=value.hex()
    for site in (0x2E26110,0x2E24390,0x2E24B90,0x2E23C00,0x2E22560,0x2E223C0,
                 0x2E25B00,0x2E4CAF0,0x2E21BF0,0x36E6220,0x2E220C0,0x36DCEA0):
        if not any(row['address']==site for row in config['guards']):
            config['guards'].append(dict(address=site,hex=native.rd(site,16).hex()))
    observer=Path(__file__).with_name('villa_native_cross_root_probe_20261203.js')
    check_path=observer.with_name('villa_cross_root_native_trampoline_check_20261203.json')
    check=json.loads(check_path.read_bytes())
    if not check['passed'] or check['source']['sha256']!=sha256(observer.read_bytes()).hexdigest():
        raise ValueError('native trampoline preflight is stale or failed')
    frozen=HERE/'backups/villa_native_cross_root_probe_20261203'/str(time.time_ns())
    frozen.mkdir(parents=True)
    manifest=[]
    for source in (Path(__file__),observer,Path(__file__).with_name('run_villa_native_cross_root_probe_admin_20261203.ps1'),
                   Path(__file__).with_name('run_villa_native_root_cache_probe_20261203.py'),check_path,
                   HERE/'npc_terrain.py',HERE/'static/npc/villa_root_cache_repair.js'):
        destination=frozen/source.name
        shutil.copyfile(source,destination)
        manifest.append(dict(path=str(source),frozen=str(destination),sha256=sha256(destination.read_bytes()).hexdigest()))
    (frozen/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    script='globalThis.VILLA_NATIVE_CROSS_ROOT_CONFIG='+json.dumps(config)+';'+chr(10)+observer.read_text(encoding='utf-8')
    original_hook,original_probe=npc_terrain.build_hook,lifecycle.verify.native_probe
    original_prepare=lifecycle.verify.prepare
    original_qa=lifecycle.verify.QA
    lifecycle.verify.QA=HERE/'villa_native_cross_root_verify_20261203'/str(time.time_ns())
    lifecycle.verify.QA.mkdir(parents=True)
    inventory={}
    def prepare_stock(**kwargs):
        from native_purchase_store import PurchaseStore
        from role_appearance_store import store_path,item_policies
        original_prepare(**kwargs)
        actor=json.loads((lifecycle.verify.QA/'offline_roles.json').read_bytes())['roles'][0]['actor_id']
        path=store_path(lifecycle.verify.QA,actor)
        store=PurchaseStore(path,actor,item_policies())
        if store.state.villa_furniture.get('entities'):
            raise ValueError('cross-root stock setup requires an empty QA layout')
        inventory.update(path=str(path),actor=actor,original=store.state.furniture[801],temporary=6,restored=False)
        draft=deepcopy(store.state);draft.furniture[801]=6;store._commit(draft)
        print(json.dumps(dict(qa_stock=inventory)),flush=True)
    lifecycle.verify.prepare=prepare_stock
    npc_terrain.build_hook=lambda:original_hook(villa_root_cache=installed_patch)+chr(10)+script
    def three_walls(*args,**kwargs):
        return original_probe(*args,**kwargs,edit_count=3,static_scene=True)
    lifecycle.verify.native_probe=three_walls
    started,error=time.time(),None
    try:
        lifecycle.main(supervisor_pid,preview_entry=True,preview_warehouse=True)
    except BaseException as caught:
        error=repr(caught)
        raise
    finally:
        npc_terrain.build_hook,lifecycle.verify.native_probe=original_hook,original_probe
        lifecycle.verify.prepare=original_prepare
        lifecycle.verify.QA=original_qa
        owned=[record for path in offline.session_paths() if
            (record:=offline.load_record(path))['owner']['pid']==os.getpid() and record['started']>=started]
        report=dict(schema='villa-native-cross-root-probe-v1',as_of='2026-12-03',goal_status='active',
            owner_pid=os.getpid(),supervisor_pid=supervisor_pid,error=error,
            owned_sessions=[r['token'] for r in owned],config=config,frozen=str(frozen),manifest=manifest,
            qa_inventory=inventory,preview_arguments=[801,0,0,0],installed_patch=installed_patch,
            production_repair_enabled=installed_patch,permanent_game_code_patch=False,
            candidate_applied_to=('normal offline startup hook; process memory only' if installed_patch else
                'single byte during isolated synchronous scratch dispatch, restored afterward'),
            boundaries=['当前客户端完整dispatcher，真实三墙/资源/场景/物理；临时动作不提交。',
                        '目标是从地皮根换到现有首面墙；新位置是首墙上方400的显式动作输入，物理命中与原回退帧均记录。',
                        '不等于两普通家具支持根、完整实际附着、鼠标操作或GPU融合验收。'])
        if inventory and all(r['state']=='complete' for r in owned):
            from native_purchase_store import PurchaseStore
            from role_appearance_store import item_policies
            store=PurchaseStore(inventory['path'],inventory['actor'],item_policies())
            if store.state.villa_furniture.get('entities') or store.state.furniture[801]!=inventory['temporary']:
                inventory['error']='QA layout or inventory not restored by lifecycle; preserve stock for inspection'
            else:
                draft=deepcopy(store.state);draft.furniture[801]=inventory['original'];store._commit(draft)
                fresh=PurchaseStore(inventory['path'],inventory['actor'],item_policies())
                inventory.update(restored=fresh.state.furniture[801]==inventory['original'],
                    final_layout_version=fresh.state.villa_furniture['version'],
                    final_sha256=sha256(Path(inventory['path']).read_bytes()).hexdigest())
        output=frozen/'native_cross_root_failure.json'
        if len(owned)==1:
            record=owned[0]
            hook=HERE/'offline_sessions'/(record['token']+'.hook.jsonl')
            rows=[json.loads(l) for l in hook.read_text(encoding='utf-8').splitlines()]
            results=[r['payload'] for r in rows if r.get('type')=='send' and
                     r['payload'].get('kind')=='villa_native_cross_root_probe']
            patch_events=[r['payload'] for r in rows if r.get('type')=='send' and
                          r['payload'].get('kind')=='villa_root_cache_repair']
            report.update(results=results,patch_events=patch_events,session_record=record,
                          hook_sha256=sha256(hook.read_bytes()).hexdigest())
            output=HERE/'offline_sessions'/(record['token']+'.native_cross_root.json')
        output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
        if json.loads(output.read_bytes())!=report:raise ValueError('cross-root report readback differs')
        print(json.dumps(dict(report=str(output),owned_sessions=report['owned_sessions'],error=error),ensure_ascii=False),flush=True)
    if len(owned)!=1 or len(results)!=1 or not results[0]['completed'] or not inventory['restored']:
        raise SystemExit('当前完整Modify解除附着对照未通过')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supervisor-pid',type=int,required=True)
    parser.add_argument('--installed-patch',action='store_true')
    args=parser.parse_args()
    main(args.supervisor_pid,args.installed_patch)
