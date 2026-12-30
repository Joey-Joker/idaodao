"""查询真实本地角色的奇珍心愿，复用角色档与跨角色journal。"""
from native_purchase_store import PurchaseError,PurchaseStore,purchase_save_guard,transaction_lock
from native_role_store import load_roles
from role_appearance_store import store_path
import rare_peer_protocol as wire


def handle(service,inner):
    mall = service.c.active[2]
    store = mall.store
    try:
        target,kind,callback = wire.decode(inner,mall.actor)
    except ValueError as error:
        service.emit('rare_peer_query_rejected',actor=mall.actor,reason=str(error))
        return []
    try:
        with transaction_lock(store),purchase_save_guard:
            store.assert_current_save()
            now = int(store.wall_clock())
            if not 1<=now<=2**31-1:
                raise PurchaseError('他人心愿查询时间超出原协议')
            if kind!=2:
                raise PurchaseError('尚未接入此原角色查询类型')
            roles = load_roles(store.path.parent/'offline_roles.json') or ()
            if not any(role['actor_id']==target for role in roles):
                raise PurchaseError('他人心愿查询目标不存在')
            path = store_path(store.path.parent,target)
            if not path.is_file():
                raise PurchaseError('他人心愿查询目标尚无可用存档')
            peer = store if target==mall.actor else PurchaseStore(path,target,store.policies,
                wall_clock=store.wall_clock,mono_clock=store.mono_clock)
            if peer.state.rare_wishes and now<peer.state.rare_wishes['updated']:
                raise PurchaseError('他人心愿查询时间早于原心愿设置')
            reply = wire.result(target,callback,state=peer.state,now=now)
        return [reply]
    except (ValueError,OSError) as error:
        service.emit('rare_peer_query_rejected',actor=mall.actor,target=target,reason=str(error))
        return [wire.result(target,callback,error=-120008)]
