"""完整编译原始ActorGenderIsMatching分支，不执行Lua或省略其他效果。"""
import json,re
from pathlib import Path
from gift_catalog import CALL,compile_row,parse_fixed,reward_grants

ROOT=Path(__file__).resolve().parent
IF=re.compile(r'if\s+ActorGenderIsMatching\(\s*([012])\s*\)\s+then\b')
ELSE=re.compile(r'else\b');END=re.compile(r'end\b');SPACE=re.compile(r'[\s;]*')
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')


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


def compile_gender(row,items,policies):
    paths=branch_scripts(row['other_effect'])
    bindings={int(k):r['binding']for k,r in policies.items()}
    branches={};result=None
    for gender,script in paths.items():
        compiled=compile_row(dict(row,other_effect=script),items,bindings)
        branches[gender]=compiled['grants'];result=compiled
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
    products=json.loads((ROOT/'static/mall/catalog.json').read_bytes())['products']
    pending={str(i['template_id'])for p in products for i in p['items']};seen=set()
    while pending:
        key=pending.pop()
        if key in seen:continue
        seen.add(key);rule=doc['items'].get(key)
        if rule is None:
            row=rows.get(key)
            if row is None or 'ActorGenderIsMatching'not in row['other_effect']:continue
            try:rule=compile_gender(row,items,audit['item_policies'])
            except ValueError:continue
            doc['items'][key]=rule;doc['unsupported'].pop(key,None)
        pending.update(str(g['template_id'])for g in reward_grants(rule))
