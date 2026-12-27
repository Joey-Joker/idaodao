"""Exact original Peacock final-chapter cosmetic contract.

76C9 copies the owned Shenbing rows to actor component1+1414. The original
actor updater consults those rows and adds/removes client BuffBehavior300067
through its native behavior manager once Shenbing13 reaches16 and its
original equipment/appearance template lookup finds6100205. C6 success
also displays the original FX activation notice. Neither ID is a gameplay
Buff161 ID, a FashionID, or an additional CommonReward/bag grant.

See static/shenbing/PEACOCK_FINAL_FX_AUDIT_20261102.json and
static/shenbing/peacock_actor_behavior_audit_20261102.json.
Durable ownership is the existing saved Shenbing level;
the ordinary absolute C9 on upgrade/relogin supplies its actor projection.
The original equipment/visual settings remain authoritative for visibility.
This adapter accepts only the audited row, never arbitrary future FX flags.
"""
import copy
import hashlib
import json
from functools import lru_cache

from native_purchase_store import PurchaseError
from native_shenbing_catalog import DEFAULT_CATALOG

CATALOG_SHA256='b1c809b58a126ea926d3b8abba5961202b98d2b6953d20ea7e41b8e2e34ad065'
ROW_SHA256='a7d2a069896d03036001346a77330bc7a915a74d074af5931522eb68122253a4'
FX_FLAGS=frozenset(('m_nFxItemId','m_bFxActive','m_nBuffBehaviorId'))


def _canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode('utf8')


@lru_cache(maxsize=1)
def _original_row():
    raw=DEFAULT_CATALOG.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=CATALOG_SHA256:
        raise PurchaseError('Unverified ShenBing FX resource source')
    row=json.loads(raw)['tables']['ShenbingLevelPttTable']['1316']
    if hashlib.sha256(_canonical(row)).hexdigest()!=ROW_SHA256:
        raise PurchaseError('Unverified ShenBing FX resource row')
    return row


def fulfilled_flags(catalog,plan,progress,command):
    """Pure pre-commit verification of effects fulfilled by normal C9+C6.

    The caller still owns every ordinary gate, cost, profile preparation and
    atomic save. No inventory, packet, callback or target state is modified.
    Other transitions retain the caller's unsupported-effect rejection.
    """
    if not any(plan['granted_flags'].get(name) for name in FX_FLAGS):return frozenset()
    if (plan['source']==dict(table='ShenbingLevelPttTable',row_id=1416)
        and command==dict(action='levelup_shenbing',value=14)
        and plan['granted_flags'].get('m_bFxActive')==1
        and not plan['granted_flags'].get('m_nFxItemId')
        and not plan['granted_flags'].get('m_nBuffBehaviorId')):
        return frozenset(('m_bFxActive',))
    if plan['source']!=dict(table='ShenbingLevelPttTable',row_id=1316):return frozenset()
    row=_original_row()
    expected=copy.deepcopy(progress)
    owned=expected['rows'].get(13)
    if command!=dict(action='levelup_shenbing',value=13) or owned is None or owned['level']!=15:
        raise PurchaseError('Unverified ShenBing FX transition')
    owned['level']=16
    flags={name:row[name] for name in (
        'm_bIsAdvanceLevel','m_nRewardId','m_nFxItemId','m_bFxActive',
        'm_nBuffBehaviorId','m_nSkillDecoIdArray')}
    checks=(
        (catalog.levels.get((13,16)),row),
        (plan['target'],expected),
        (plan['granted_flags'],flags),
        (plan['granted_skills'],row['m_nSkillIdArray']),
        (plan['costs'],dict(silver_total=0,shenbing_soul=0)),
        (plan['materials'],[dict(template_id=1082002,count=400),dict(template_id=1082003,count=150)]),
        (plan['response'],dict(action='levelup_shenbing',resource_id=13,shenbing_id=13,dst_level=16)),
    )
    if any(_canonical(actual)!=_canonical(required) for actual,required in checks):
        raise PurchaseError('Unverified ShenBing FX contract')
    return FX_FLAGS
