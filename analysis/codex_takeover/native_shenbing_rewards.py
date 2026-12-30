"""Audited CommonReward physical grants for a caller-owned atomic transaction.

No currencies/titles/achievements or gameplay side effects are dropped. The
caller supplies an isolated proposed State, writes its ShenBing receipt and
commits once; this module never commits or changes the live store itself.
"""
import copy,json
from pathlib import Path
from native_purchase_store import Offer,PurchaseError,integer as _store_integer

ROOT=Path(__file__).resolve().parent
DEFAULT_PATH=ROOT/'static/shenbing/reward_catalog.json'
SCHEMA='original-shenbing-rewards'
SCALARS=('friendly_value','friendly_op_type','friendly_op_id','xiuwei','tongxin_exp','mentor_points')
ARRAYS=('item_ids','item_counts','item_bind','money_types','money_counts','title_ids','achievement_ids',
        'force_ids','force_points','score_types','score_counts')
SIDE_EFFECTS=SCALARS+('money_types','money_counts','title_ids','achievement_ids',
                     'force_ids','force_points','score_types','score_counts')
EXPIRY=('expire_type','expire_duration','expire_cron_bytes','expire_type2','expire_duration2','expire_cron2_bytes')
POLICY_FIELDS=('id','kind','binding','ext_param_type','type_param')+EXPIRY


class RewardError(PurchaseError):pass


def integer(*args):
    try:return _store_integer(*args)
    except PurchaseError as error:raise RewardError(str(error)) from error


def physical_grants(row,policies,items):
    if type(row) is not dict or set(row)!=set(('id','need_notify')+SCALARS+ARRAYS):
        raise RewardError('invalid_common_reward_fields')
    integer(row['id'],1,2**31-1,'reward ID');integer(row['need_notify'],0,1,'reward notification')
    for key in SCALARS:integer(row[key],-2**31,2**31-1,'reward '+key)
    for key in ARRAYS:
        if type(row[key]) is not list or len(row[key])>4096:raise RewardError('invalid_reward_array '+key)
        for value in row[key]:integer(value,-2**31,2**31-1,'reward '+key)
    for fields in (('item_ids','item_counts','item_bind'),('money_types','money_counts'),
                   ('force_ids','force_points'),('score_types','score_counts')):
        if len({len(row[key]) for key in fields})!=1:raise RewardError('mismatched_reward_arrays '+str(fields))
    # Scalar effects are checked separately; never use list truthiness to treat
    # a nonempty all-zero native placeholder as a real award.
    unsupported=[key for key in SIDE_EFFECTS if
                 (any(row[key]) if type(row[key]) is list else row[key]!=0)]
    if unsupported:raise RewardError('non_physical_reward_effects '+','.join(unsupported))
    grants=[]
    for tid,count,binding in zip(row['item_ids'],row['item_counts'],row['item_bind']):
        integer(tid,1,2**31-1,'reward template');integer(count,1,65535,'reward count');integer(binding,0,1,'reward binding')
        policy=policies.get(str(tid));item=items.get(str(tid))
        if type(policy) is not dict or set(policy)!=set(POLICY_FIELDS):raise RewardError('missing_or_invalid_item_policy '+str(tid))
        if type(item) is not dict or item.get('kind') not in ('normal','equipment') or policy['kind']!=item['kind']:
            raise RewardError('unsupported_reward_item '+str(tid))
        integer(policy['id'],1,2**31-1,'policy item ID')
        if policy['id']!=tid:raise RewardError('foreign_item_policy')
        integer(policy['binding'],0,2,'item binding')
        for field in EXPIRY:integer(policy[field],0,2**31-1,'item expiry')
        for field in ('ext_param_type','type_param'):integer(policy[field],-2**31,2**31-1,'item extension')
        if any(policy[key] for key in EXPIRY):raise RewardError('special_item_expiration '+str(tid))
        # CommonReward has an explicit0/1 grant binding. Original bind-always
        # item policy2 remains binding even if the row's grant flag is0.
        grants.append(dict(template_id=tid,count=count,flags=int(bool(binding) or policy['binding']==2)))
    return grants


class ShenbingRewards:
    def __init__(self,data=None,*,path=None,items=None):
        self.data=copy.deepcopy(data) if data is not None else json.loads(Path(path or DEFAULT_PATH).read_text(encoding='utf-8'))
        if type(self.data) is not dict or self.data.get('schema')!=SCHEMA or self.data.get('version')!=1:raise RewardError('invalid_reward_catalog')
        self.rows=self.data['rewards'];self.policies=self.data['item_policies']
        self.items=items if items is not None else json.loads((ROOT/'static/mall/item_catalog.json').read_text(encoding='utf-8'))['items']
        if data is None and path is None:
            ov_path=ROOT/'static/shenbing/dabei_shenjian_1223.json'
            if ov_path.is_file():
                ov=json.loads(ov_path.read_text(encoding='utf-8'))
                self.rows.update(ov.get('rewards',{}))
                self.policies.update(ov.get('reward_item_policies',{}))
                if items is None:self.items.update(ov.get('items',{}))

    def quote(self,reward_id):
        integer(reward_id,1,2**31-1,'reward ID')
        row=self.rows.get(str(reward_id))
        if row is None:raise RewardError('unrecovered_common_reward '+str(reward_id))
        if row.get('id')!=reward_id:raise RewardError('foreign_common_reward')
        return physical_grants(row,self.policies,self.items)

    def deliver(self,store,proposed,reward_id):
        if proposed is store.state:raise RewardError('reward_requires_isolated_state')
        grants=self.quote(reward_id)
        for index,grant in enumerate(grants):
            source=self.items[str(grant['template_id'])];policy=store.policies.get(grant['template_id'])
            if policy is None or policy.kind!=source['kind']:raise RewardError('reward_store_template_mismatch')
            if 'durability' in source and policy.durability!=(source['durability'] or 0):raise RewardError('reward_store_durability_mismatch')
            if 'stack_limit' in source and policy.stack_limit!=(1 if source['kind']=='equipment' else max(1,min(65535,source['stack_limit']))):
                raise RewardError('reward_store_stack_limit_mismatch')
            offer=Offer(f'shenbing.reward.{reward_id}.{index}',grant['template_id'],grant['count'],'points',0,grant['flags'])
            store._offer(offer);store._deliver(proposed,offer,1)
        return grants
