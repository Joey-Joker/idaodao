"""Level changes on the owning session, using the original551 notification.

Preparation encodes every packet before any durable write. The existing
two-file intent/receipt is also used online; no character handlers are rebuilt.
"""
import copy,json
from functools import lru_cache
from pathlib import Path

class LevelDeliveryError(OSError):
    """Level is durable but its live-session projection must be retried."""

@lru_cache(maxsize=1)
def xp_thresholds():
    root=Path(__file__).resolve().parent/'static'
    rows=json.loads((root/'attr_level_rows.json').read_text(encoding='utf8'))
    careers=json.loads((root/'careers/career_skill_profiles.json').read_text(encoding='utf8'))['careers']
    ids={r['enum']:r['career_id'] for r in careers}
    return {(ids[r['career']],int(r['level'])):int(r['levelupexp']) for r in rows}

def align_identity(state,role,*,now,schedule=None):
    """Match level-dependent caps without refilling vitality or resetting jobs."""
    p=state.identity
    if p.get('vitality'):
        import identity_vitality_policy as recovery
        if schedule is None:
            from native_identity import vitality_schedule
            schedule=recovery.player_schedule(state,vitality_schedule())
        from vitality_state import advance,base_maximum,UINT32_MAX,validate
        v=advance(p['vitality'],now,schedule)
        cap=base_maximum(role['career'],role['level'])
        v.update(maximum=cap,current=min(v['current'],cap),last_update=now,
                 restore_sec=60 if cap else 0,restore_count=cap//100)
        v['next_restore']=now+60 if cap and v['current']<cap else UINT32_MAX
        p['vitality']=validate(v)
        p['activities']['vitality_recovery_policy']=recovery.metadata()
    if p.get('core'):
        from identity_catalog import IdentityCatalog
        row=IdentityCatalog().exp[role['level']];exp=p['core']['talent_exp']
        exp['max_exp']=int(row['iExpMax']);exp['max_cost_exp']=int(row['iCostMax'])
        exp['exp']=min(exp['exp'],exp['max_exp'])

class OnlineLevel:
    def __init__(self,coordinator,emit=lambda *a,**k:None):self.c=coordinator;self.emit=emit
    def ready(self):
        c=self.c
        return bool(c.scene_ready and len(c.active)>=3 and not c.active[2].store.state.travel.get('pending'))
    def __call__(self,mall,role,command,request_id):
        try:return self._apply(mall,role,command,request_id)
        except (OSError,ValueError) as error:
            receipt=mall.store.state.gm_history.get(request_id,{})
            result=receipt.get('result',{})
            if (receipt.get('command')==command and result and not result.get('_pending_role_write')
                    and not result.get('failed')):
                raise LevelDeliveryError(str(error)) from error
            raise
    def _apply(self,mall,role,command,request_id):
        if not self.ready():raise ValueError('请等待角色进入地图并完成传送')
        c=self.c;old=mall.store.state.gm_history.get(request_id)
        completed=old is not None and not old['result'].get('_pending_role_write')
        if completed and old['command']!=command:raise ValueError('请求编号已用于其他操作')
        target_role=dict(role,level=command['level'])
        # Recover delivery after a committed change. Reconcile the CURRENT
        # durable role, never the old receipt's target after a newer change.
        if completed:
            from native_role_store import load_roles
            target_role=next((r for r in load_roles(mall.store.path.parent/'offline_roles.json')
                              if r['actor_id']==mall.actor),None)
            if target_role is None:raise ValueError('角色不存在')
            if target_role['career']!=role['career']:raise ValueError('角色职业已改变，请重新进入角色')
        prepared={}
        def prepare(target_role,state):
            from native_level_projection import prepare as prepare_projection
            prepared.update(prepare_projection(c,role,target_role,state,rescale=not completed,left_exp=0))
            return prepared['profile']
        from gm_levels import execute_level
        if completed:prepare(target_role,copy.deepcopy(mall.store.state))
        result,_=execute_level(mall,role,command,request_id,prepare=prepare,online=True)
        from native_level_projection import publish
        packets=publish(c,mall,role,prepared)
        if result.get('requires_relogin'):
            result=dict(result,requires_relogin=False,message=f"在线等级已同步为{role['level']}，属性已同步")
        self.emit('gm_level_reconciled' if completed else 'gm_level_changed',actor=role['actor_id'],level=role['level'],previous=result['previous_level'])
        if result['level']!=role['level']:result=dict(result,runtime_level=role['level'])
        return result,packets
