"""Historical fixed gifts under an explicitly selected local DATE policy."""
from functools import cache
from hashlib import sha256
from pathlib import Path
import json

from gift_simple_rules import ROOT, compile_simple

SOURCE = Path(__file__).resolve().parent / 'static/gifts/date_fixed_gift_resources_20261204.json'
SHA256 = '4331c5f23477086f8dda2bb80a990ec4268a1aaa35269898f45ffad413a10592'
LIFETIME = ('expire_type', 'expire_duration', 'expire_type2', 'expire_duration2',
            'expire_cron_bytes', 'expire_cron2_bytes', 'count_limit_id')
FESTIVAL_GIFTS = {
    '2400140': ('礼包', '2400143', '天涯跨年礼',
                '三十级起单开，保留原到期时间。沿用辞旧迎新礼，每盒获得五十金碎银、二十瓶沐雨·天降一，杉木、板岩各十五份，丝绒、精铁、赤金、上等皮革、丝绸各二百八十份。'),
    '2400145': ('礼包', '2400143', '礼包（未注明活动）',
                '三十级起单开，无期限。沿用辞旧迎新礼，每盒获得五十金碎银、二十瓶沐雨·天降一，杉木、板岩各十五份，丝绒、精铁、赤金、上等皮革、丝绸各二百八十份。'),
    '2410151': ('鸟巢之约大礼包', '2410139', '鸟巢之约大礼包',
                '三十级起单开，保留原到期时间。沿用邀月临风大礼包，每盒获得五十金碎银、二十枚佳节令、两瓶沐雨·天降二和四枚群侠令。'),
    '2410304': ('临时宝箱需替换', '2410303', '临时宝箱需替换',
                '三十级起单开，保留原到期时间。沿用瑞雪迎年礼，每箱获得五个神兵秘匣·地藏、十瓶沐雨·天降二、两百金碎银、四枚群侠令、五级琢磨材料和佳节令各一百份。'),
}

@cache
def resources():
    raw = SOURCE.read_bytes()
    if sha256(raw).hexdigest() != SHA256:
        raise ValueError('Original historical DATE gift resources changed')
    return json.loads(raw)


@cache
def date_lifetimes():
    dates = {key: {field: source['policy'][field] for field in LIFETIME[:-1]}
             for key, source in resources()['sources'].items()}
    for key in FESTIVAL_GIFTS.keys()-{'2400145'}:
        dates[key] = dates['2410139'].copy()
    return dates


def apply_rules(doc):
    data = resources()
    rows = json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    policies = json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    items = json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    limits = json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
    bindings = {int(key): value['binding'] for key, value in policies.items()}
    for key, saved in data['sources'].items():
        row, policy = rows[key], policies[key]
        if row != saved['row'] or policy != saved['policy']:
            raise ValueError('Original historical DATE source changed:'+key)
        if tuple(policy[field] for field in LIFETIME) != (1,0,0,0,0,0,0):
            raise ValueError('Historical DATE source controls changed:'+key)
        reward_script = saved.get('reward_script', row['other_effect'])
        rule = compile_simple(dict(row, other_effect=reward_script), items, bindings, money_limits=limits)
        rule['script'] = row['other_effect']
        for grant in rule['grants']:
            target = str(grant['template_id'])
            if policies[target] != data['reward_policies'][target] or any(policies[target][field] for field in LIFETIME):
                raise ValueError('Original historical DATE reward controls changed:'+target)
        rule['date_cutoff_policy'] = 'explicit_instance_deadline_or_unset_local'
        rule['policy'] = ('Local historical DATE policy: an unset instance deadline permits use; '
                          'a nonzero instance deadline remains authoritative and is rejected at expiry. '
                          'No historical event cutoff is invented.')
        if rule != saved['expected_rule']:
            raise ValueError('Original historical DATE fixed rule changed:'+key)
        doc['items'][key] = rule
        doc['unsupported'].pop(key, None)

    # 只借用已确认的奖励脚本，等级、调息、期限仍取自持有的实物。
    for key,(name,reference,label,note) in FESTIVAL_GIFTS.items():
        source = rows[key]
        explain = '开启可获得绑定物品：\r\n' if key=='2410304' else ''
        dated = key in date_lifetimes()
        if (source != dict(rows['2410139'], id=int(key), name=name, explain=explain)
                or bindings[int(key)] != 2 or policies[key]['count_limit_id']
                or tuple(policies[key][field] for field in LIFETIME[:-1]) != (int(dated),0,0,0,0,0)):
            raise ValueError('旧活动礼包的使用条件或时限已变化：'+name)
        reward_script = data['sources'].get(reference,{}).get('reward_script',rows[reference]['other_effect'])
        rule = compile_simple(dict(source,other_effect=reward_script),items,bindings,money_limits=limits)
        rule.update(script=source['other_effect'],gift_label=label,policy=note)
        if dated:
            rule['date_cutoff_policy']='explicit_instance_deadline_or_unset_local'
        doc['items'][key] = rule
        doc['unsupported'].pop(key, None)
