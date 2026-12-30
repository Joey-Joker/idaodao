"""完整编译原始ActorGenderIsMatching分支，不执行Lua或省略其他效果。"""
import json,re
from hashlib import sha256
from pathlib import Path
from gift_catalog import CALL,compile_row,parse_fixed,reward_grants
from gift_reward_roots import consumer_rewards,reward_item_roots

ROOT=Path(__file__).resolve().parent
IF=re.compile(r'if\s+ActorGenderIsMatching\(\s*([012])\s*\)\s+then\b')
ELSE=re.compile(r'else\b');END=re.compile(r'end\b');SPACE=re.compile(r'[\s;]*')
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')
SINGLE_REWARD_POOLS={1001029:(9704,9705),2490079:(9704,9705),2490100:(9785,9786)}
SINGLE_REWARD_SOURCE=ROOT/'static/gifts/gender_single_reward_pools_20261130.json'
SINGLE_REWARD_SHA256='9c2fa01345797f64922a7ebe4ffd3413b1e7f45c16e72af6f62313ed379fa53a'


def single_reward_pools():
    raw=SINGLE_REWARD_SOURCE.read_bytes()
    if sha256(raw).hexdigest()!=SINGLE_REWARD_SHA256:
        raise ValueError('Original gender single-reward pool resources changed')
    doc=json.loads(raw)
    if doc['schema']!='original-gender-single-reward-pools-v1':raise ValueError('Invalid gender single-reward pool schema')
    return {pool['m_nId']:pool for pool in doc['pools']}


def branch_scripts(script):
    # Two original rows retain serialized CRLF between complete statements.
    # No strings/expressions other than the fixed grammar are accepted.
    text=script.replace('\\r\\n','\n');offset=0;conditional=False
    def sequence():
        nonlocal offset,conditional
        paths={gender:[]for gender in range(3)}
        while True:
            offset=SPACE.match(text,offset).end()
            if offset==len(text)or ELSE.match(text,offset)or END.match(text,offset):return paths
            grant=CALL.match(text,offset)
            if grant:
                literal=grant.group(0);parse_fixed(literal);offset=grant.end()
                literal=literal.strip().removesuffix(';').rstrip()
                for path in paths.values():path.append(literal)
                continue
            branch=IF.match(text,offset)
            if branch is None:raise ValueError('unsupported_gender_gift_statement')
            conditional=True;gender=int(branch[1]);offset=branch.end();yes=sequence()
            alternative=ELSE.match(text,offset)
            if alternative:
                offset=alternative.end();no=sequence()
            else:no={g:[]for g in range(3)}
            end=END.match(text,offset)
            if end is None:raise ValueError('incomplete_gender_gift_branch')
            offset=end.end()
            for g,path in paths.items():path.extend(yes[g]if g==gender else no[g])
    paths=sequence();offset=SPACE.match(text,offset).end()
    if offset!=len(text)or not conditional:raise ValueError('incomplete_or_nonconditional_gender_gift')
    return {g:';'.join(path)for g,path in paths.items()}


def compile_gender(row,items,policies,*,money_limits=None):
    script=row['other_effect'];money_script=''
    if row['id'] in SINGLE_REWARD_POOLS:
        from gift_decoded_cached_rules import compile_pool
        pools=single_reward_pools()
        for pid in SINGLE_REWARD_POOLS[row['id']]:
            call=f'LuaActorUseRandomBox({pid})'
            if script.count(call)!=1:raise ValueError('unrecovered_gender_single_pool_script')
            compiled=compile_pool(pools[pid],items,policies)
            if len(compiled['groups'])!=1:raise ValueError('not_a_single_gender_reward_group')
            group,=compiled['groups']
            if (group['probability']!=dict(numerator=1,denominator=1) or group['rounds']!=1
                or len(group['choices'])!=1):raise ValueError('not_a_deterministic_gender_reward')
            choice,=group['choices']
            if len(choice['grants'])!=1 or choice.get('wallet_grants'):raise ValueError('not_a_single_gender_item_reward')
            grant,=choice['grants']
            script=script.replace(call,f'AddGoods({grant["template_id"]},{grant["count"]},{str(grant["bound"]).lower()})')
    if row['id']==1001156:
        money_script='LuaAddActorMoney(1,10000000);LuaAddActorMoney(2,200000);'
        if money_limits is None or not script.endswith(money_script):
            raise ValueError('unrecovered_original_mixed_gender_money')
        script=script[:-len(money_script)]
    paths=branch_scripts(script)
    bindings={int(k):r['binding']for k,r in policies.items()}
    branches={};result=None
    for gender,script in paths.items():
        if not script and not money_script:
            branches[gender]=[]
            continue
        if money_script:
            from gift_simple_rules import compile_simple
            compiled=compile_simple(dict(row,other_effect=script+';'+money_script),items,bindings,money_limits=money_limits)
        else:compiled=compile_row(dict(row,other_effect=script),items,bindings)
        branches[gender]=compiled['grants'];result=compiled
    if result is None:raise ValueError('no_gender_gift_rewards')
    required={str(row['id']),*[str(g['template_id'])for group in branches.values()for g in group]}
    if any(k not in policies for k in required):raise ValueError('missing_original_gender_reward_policy')
    if any(policies[k][f]for k in required for f in LIFETIME):raise ValueError('unrecovered_gender_gift_lifetime_or_limit')
    result.pop('grants');result.update(script=row['other_effect'],mode='native_gender',gender_grants=branches)
    return result


def apply_gender_rules(doc):
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['schema']!='tianya-mall-original-resource-audit-v1'or not audit['read_only']:
        raise ValueError('Original gender gift policies missing')
    policies=audit['item_policies']|consumer_rewards()['extra_item_policies']
    pending=reward_item_roots(ROOT/'static/mall');seen=set()
    while pending:
        key=pending.pop()
        if key in seen:continue
        seen.add(key);rule=doc['items'].get(key)
        if rule is None:
            row=rows.get(key)
            if row is None or 'ActorGenderIsMatching'not in row['other_effect']:continue
            try:rule=compile_gender(row,items,policies,money_limits=audit['money_limits'])
            except ValueError:continue
            doc['items'][key]=rule;doc['unsupported'].pop(key,None)
        pending.update(str(g['template_id'])for g in reward_grants(rule))


def apply_original_gender_rules(doc):
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    limits=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
    for key in list(doc['unsupported']):
        row=rows[key]
        if 'ActorGenderIsMatching'not in row['other_effect']:continue
        try:rule=compile_gender(row,items,policies,money_limits=limits)
        except ValueError:continue
        doc['items'][key]=rule
        del doc['unsupported'][key]
