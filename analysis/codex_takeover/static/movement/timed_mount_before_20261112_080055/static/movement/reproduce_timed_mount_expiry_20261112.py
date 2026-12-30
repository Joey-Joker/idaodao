"""只用临时档复现限时坐骑到期后原骑乘租约/速度未清理；不开放商品。"""
from pathlib import Path
import copy,json,sys
CORE=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(CORE))
from static.movement.test_mount_speed import MountSpeedTests
from native_mount_status import speed_source
from native_career_speed_runtime import prepare,Unavailable
from native_career_speed_owner import KEY

MountSpeedTests.setUpClass();case=MountSpeedTests()
try:
    f,e,context=case.case(4013005)
    case.mount(f,e)
    previous=list(e.state['status'][KEY]['effective'])
    proposed=copy.deepcopy(f.store.state)
    fid=next(iter(proposed.fashion_owned));proposed.fashion_owned[fid]=1
    f.store._commit(proposed);f.r.mall._restore()
    error=None
    try:speed_source(e,e.state,context['scope'],e.clock(),f.store.state)
    except ValueError as failure:error=str(failure)
    assert error=='骑乘速度缺少当前已穿戴坐骑',error
    context=dict(context,now=e.clock())
    projection=prepare(f.r,e,e.state,context,f.store.state)
    assert isinstance(projection,Unavailable),type(projection)
    retained='11017'in e.state.get('buffs',{}).get(str(e.actor),{})
    assert retained
    report=dict(schema='offline-timed-mount-expiry-reproduction-v1',temporary_store=True,
        original_mount_template=4013005,fashion_id=fid,synthetic_expiry=1,
        original_paid_mount_phase_accepted=True,previous_emitted_speed=previous,
        expired_mount_projection_removed=True,ride_11017_retained=retained,
        speed_source_error=error,speed_prepare_type=type(projection).__name__,speed_prepare_reason=projection.reason,
        result='已复现：到期外观消失，但骑乘租约和已发布速度未恢复；23限时坐骑马具继续禁用',
        game_process_access=False,real_role_modified=False)
    path=CORE/'static/movement/timed_mount_expiry_reproduction_20261112.json'
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False))
finally:case.doCleanups()
