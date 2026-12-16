"""独立存档创建两张真实方桌，验收支持根射线及原附着帧并回收。"""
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


def main(supervisor_pid,attachment=False):
    import npc_terrain
    import offline_prototype as offline
    from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence,native
    observer=Path(__file__).with_name('villa_support_surface_probe_20261203.js')
    attachment_observer=observer.with_name('villa_support_attachment_observer_20261203.js')
    preflight=observer.with_name('villa_support_surface_trampoline_check_20261203.json')
    check=json.loads(preflight.read_bytes())
    if not check['passed'] or check['source_sha256']!=sha256(observer.read_bytes()).hexdigest():
        raise ValueError('support surface native trampoline check is stale or failed')
    guards=[]
    for address in (0x36dcea0,0x2e220c0,0x36e6220,0x36d5290,0x2e4caf0,0x1ab6a10):
        evidence=function_evidence(address)
        start,end=map(lambda n:int(n,16),evidence['range'])
        guards.append(dict(address=start,hex=native.rd(start,end-start).hex()))
    config=dict(guards=guards,template=2010,entity_spacing=1000.)
    frozen=HERE/'backups/villa_support_surface_probe_20261203'/str(time.time_ns())
    frozen.mkdir(parents=True)
    manifest=[]
    for source in (Path(__file__),observer,preflight,Path(lifecycle.__file__),Path(lifecycle.verify.__file__),
                   Path(__file__).with_name('villa_native_observer_20261128.js'),
                   HERE/'npc_terrain.py',HERE/'static/npc/villa_root_cache_repair.js',
                   *((attachment_observer,) if attachment else ())):
        destination=frozen/source.name;shutil.copyfile(source,destination)
        manifest.append(dict(path=str(source),frozen=str(destination),sha256=sha256(destination.read_bytes()).hexdigest()))
    (frozen/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
    original_hook,original_probe=npc_terrain.build_hook,lifecycle.verify.native_probe
    original_prepare,original_qa=lifecycle.verify.prepare,lifecycle.verify.QA
    lifecycle.verify.QA=HERE/'villa_support_surface_verify_20261203'/str(time.time_ns())
    lifecycle.verify.QA.mkdir(parents=True)
    qa=lifecycle.verify.QA
    script=('globalThis.VILLA_NATIVE_OBSERVER_TEMPLATES='+json.dumps([2010,3021] if attachment else [2010])+';'+chr(10)+
            'globalThis.VILLA_SUPPORT_SURFACE_CONFIG='+json.dumps(config)+';'+chr(10)+observer.read_text(encoding='utf-8'))
    if attachment:script+=chr(10)+attachment_observer.read_text(encoding='utf-8')
    inventory={}
    def prepare_support(**kwargs):
        from native_purchase_store import PurchaseStore
        from role_appearance_store import store_path,item_policies
        original_prepare(**kwargs)
        actor=json.loads((qa/'offline_roles.json').read_bytes())['roles'][0]['actor_id']
        path=store_path(qa,actor);store=PurchaseStore(path,actor,item_policies())
        if store.state.villa_furniture.get('entities'):raise ValueError('support QA layout is not empty')
        draft=deepcopy(store.state);draft.furniture[2010]=3;store._commit(draft)
        inventory.update(path=str(path),actor=actor,baseline=3,restored=False)
    def two_tables(*args,**kwargs):
        kwargs.update(template=2010,edit_count=2,static_scene=True,entity_spacing=1000.,support_attachment=attachment)
        return original_probe(*args,**kwargs)
    lifecycle.verify.prepare=prepare_support
    lifecycle.verify.native_probe=two_tables
    npc_terrain.build_hook=lambda:original_hook()+chr(10)+script
    started,error=time.time(),None
    try:
        lifecycle.main(supervisor_pid,preview_entry=True,preview_warehouse=True)
    except BaseException as caught:
        error=repr(caught)
    finally:
        npc_terrain.build_hook,lifecycle.verify.native_probe=original_hook,original_probe
        lifecycle.verify.prepare,lifecycle.verify.QA=original_prepare,original_qa
        owned=[record for path in offline.session_paths() if
               (record:=offline.load_record(path))['owner']['pid']==os.getpid() and record['started']>=started]
        report=dict(schema='villa-support-surface-probe-v1',as_of='2026-12-03',goal_status='active',
            owner_pid=os.getpid(),supervisor_pid=supervisor_pid,error=error,owned_sessions=[r['token'] for r in owned],
            qa=str(qa),inventory=inventory,config=config,frozen=str(frozen),manifest=manifest,support_attachment=attachment,
            boundaries=['方桌由QA协议事务创建；射线和附着帧执行当前原函数，未伪造碰撞输出。',
                        '本探针不创建附着子家具，不提交动作融合，也不等于纯鼠标或GPU验收。'])
        if inventory and len(owned)==1 and owned[0]['state']=='complete':
            from native_purchase_store import PurchaseStore
            from role_appearance_store import item_policies
            store=PurchaseStore(inventory['path'],inventory['actor'],item_policies())
            inventory.update(restored=store.state.furniture[2010]==3 and store.state.furniture[3021]==3
                and not store.state.villa_furniture['entities'],child_stock=store.state.furniture[3021],
                final_layout_version=store.state.villa_furniture['version'],
                final_sha256=sha256(Path(inventory['path']).read_bytes()).hexdigest())
        output=frozen/'support_surface_failure.json'
        if len(owned)==1:
            token=owned[0]['token'];hook=HERE/'offline_sessions'/(token+'.hook.jsonl')
            rows=[json.loads(line) for line in hook.read_text(encoding='utf-8').splitlines()]
            results=[r['payload'] for r in rows if r.get('type')=='send' and r['payload'].get('kind')=='villa_support_surface_probe']
            attachments=[r['payload'] for r in rows if r.get('type')=='send' and r['payload'].get('kind')=='villa_support_attachment_observed']
            report.update(results=results,attachments=attachments,session_record=owned[0],hook_sha256=sha256(hook.read_bytes()).hexdigest())
            if attachment:
                report['boundaries']=['两张普通方桌由QA创建；原射线与原附着帧真实命中支持面。',
                    '子家具创建、换父根、父件平移与回收由QA协议事务驱动；真实原处理器与实体表观察客户端消费。',
                    '未将QA协议输入算作纯鼠标、原完整编辑动作生成或GPU画面验收。']
            output=HERE/'offline_sessions'/(token+'.support_surface.json')
        output.write_text(json.dumps(report,ensure_ascii=False,indent=2)+chr(10),encoding='utf-8')
        if json.loads(output.read_bytes())!=report:raise ValueError('support report readback differs')
        print(json.dumps(dict(report=str(output),owned_sessions=report['owned_sessions'],error=error),ensure_ascii=False),flush=True)
    if (error is not None or len(owned)!=1 or len(results)!=1 or
            not results[0]['completed'] or not inventory['restored']):
        raise SystemExit('真实家具支持根射线或附着帧未通过')


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--supervisor-pid',type=int,required=True)
    parser.add_argument('--attachment',action='store_true')
    args=parser.parse_args();main(args.supervisor_pid,args.attachment)
