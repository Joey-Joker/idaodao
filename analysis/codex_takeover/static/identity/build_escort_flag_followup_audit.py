"""Offline follow-up joins; writes only this independent evidence report."""
from pathlib import Path
import hashlib,json,re,struct,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];sys.path.insert(0,str(ROOT))
SOURCE=HERE/'activity_resources_20261101_175115.json'
SHA='cb758bb302aae711d558f298200c088d60721f785927dd2e2056fc4a1b32bea8'
def digest(path):return dict(file=str(path.relative_to(ROOT)),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
def main():
    blob=SOURCE.read_bytes()
    if hashlib.sha256(blob).hexdigest()!=SHA:raise ValueError('new owned escort capture SHA changed')
    d=json.loads(blob);s=d['snapshot']['escort_supplies']
    if d['read_only']is not True or d['method']!='ReadProcessMemory'or s['schema']!='original-escort-supply-resources-rpm-v1':raise ValueError('original capture provenance')
    for name,count in(('normal_items',21069),('shelves',14343)):
        if s[name]['total']!=count or s[name]['complete_target_scan']is not True:raise ValueError('complete original two-table scope')
        for r in s[name]['rows']:
            if hashlib.sha256(bytes.fromhex(r['raw'])).hexdigest()!=r['raw_sha256']:raise ValueError('original row SHA changed')
    gifts_path=ROOT/'static/gifts/item_gift_rows.json';giftrows=json.loads(gifts_path.read_bytes())['items']
    from gift_catalog import load_catalog,compile_row
    from identity_contract import catalog as arrest
    from identity_treasure_catalog import catalog as treasure
    import identity_tools
    active=load_catalog()['items'];boxes=[]
    for tid in(1000045,1000046,1000047,1000188,1000049):
        r=giftrows[str(tid)];ids=sorted(set(map(int,re.findall(r'LuaActorUseRandomBox\((\d+)',r['other_effect']))))
        boxes.append(dict(template_id=tid,name=r['name'],original_script=r['other_effect'],explain=r['explain'],random_box_args=ids,
            use_rewards=r['use_rewards'],reward_id=r['reward_id'],gift_drop_ctrl=r['gift_drop_ctrl'],implemented=str(tid)in active))
    old=ROOT/'static/feature_resources/runtime_20261030_184920/items.jsonl';headers=[];done=None;counts={};matches=[]
    for line in old.open(encoding='utf8'):
        if 'loaded_gift'not in line:continue
        e=json.loads(line).get('payload',{});kind=e.get('kind')
        if kind=='loaded_gift_table':headers.append(e)
        if kind=='loaded_gift_tables_done':done=e
        if 'rows'in e:
            counts[kind]=counts.get(kind,0)+len(e['rows'])
            for r in e['rows']:
                if r['id']in{1300002,1300003,1300004,1300085,1300006}or 10301022 in r.get('item_ids',[]):matches.append(dict(kind=kind,row=r))
    if not done or done['errors']or not done['all']:raise ValueError('historical gift capture incomplete')
    # A detached compiler proof fixes NO production catalog or real inventory.
    binding_path=ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
    wanted={1001701,2100123,40102007,10301022,4022007,2100002};bindings={}
    for line in binding_path.open(encoding='utf8'):
        if 'gift_item_binding_rows'not in line:continue
        for r in json.loads(line).get('payload',{}).get('rows',[]):
            if r['id']in wanted:bindings[r['id']]=r['binding']
    tool=identity_tools.row(4022007);raw=bytes.fromhex(tool['raw']);bindings[4022007]=struct.unpack_from('<i',raw,0x98)[0]
    item_path=ROOT/'static/mall/item_catalog.json';items=json.loads(item_path.read_bytes())['items']
    items['4022007']=dict(template_id=4022007,name=tool['name'],kind='equipment')
    fixed=compile_row(giftrows['1001701'],items,bindings)
    if fixed['grants'][2]['template_id']!=10301022 or fixed['grants'][2]['count']!=10:raise ValueError('fixed original flag gift changed')
    rejects=json.loads((ROOT/'static/gifts/fixed_gift_catalog.json').read_bytes())['unsupported']
    current_treasure=treasure().data;local=json.loads((HERE/'treasure_local_reward_policy.json').read_bytes())
    report=dict(schema='original-escort-flag-followup-audit-v1',read_only=True,sources=[digest(SOURCE),digest(gifts_path),digest(old),digest(binding_path),digest(item_path),digest(HERE/'treasure_catalog.json'),digest(HERE/'treasure_local_reward_policy.json')],
        actor=d['actor'],session=d['session'],new_normal_rows=[{k:v for k,v in r.items()if k!='raw'}for r in s['normal_items']['rows']],
        shelf_count=s['shelves']['total'],token_shelves_missing=s['shelves']['missing'],shelf_rows=[dict(source=r['source'],raw_sha256=r['raw_sha256'])for r in s['shelves']['rows']],
        arrest130=arrest().ordinary_reward(130),arrest_gift_rows=boxes,
        historical_gift_tables=dict(headers=headers,done=done,counts=counts,matching_rows=matches,
            boundary='Control/Drop IDs are not proven equivalent to LuaActorUseRandomBox arguments; CommonReward1201 is a referenced subset of7685.'),
        treasure=dict(original_missing_drop_ids=current_treasure['runtime_drop_missing'],original_total=current_treasure['runtime_drop_total'],
            original_source=current_treasure['runtime_source'],current_policy=local['policy_id'],local_products=[r['template_id']for r in local['items']],
            flag_quantity_or_odds_recovered=False),
        fixed_participation_gift=dict(original=giftrows['1001701'],compiled_detached=fixed,currently_active='1001701'in active,
            current_rejection=rejects.get('1001701'),missing_legacy_reward=4022007,identity_tool_raw_sha256=tool['raw_sha256'],
            original_tool_binding=bindings[4022007],original_tool_uses=struct.unpack_from('<i',raw,0xbc)[0],
            original_acquisition_source_restored=False),
        local_choice_needed=['silver unit price per advanced flag','daily maximum flags per role in explicit UTC+8 policy'],
        currency_ui_boundary='No original silver shelf exists; cannot relabel2225/4156 silver using server price alone. A clearly local silver UI or narrowly reviewed client resource adaptation is required.',
        limitations=['Tooltip establishes acquisition activity names only, not quantity/probability or original grant timing.',
            'No shared module, production gift catalog, live process or real save changed; no additional read performed.'])
    out=HERE/'escort_flag_followup_175115_audit.json';out.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps(dict(file=str(out),new_source=SHA,normal_count=s['normal_items']['total'],shelf_count=s['shelves']['total'],token_shelves=s['shelves']['missing'],
        arrest_random=[(r['template_id'],r['random_box_args'],r['implemented'])for r in boxes],treasure_missing=len(current_treasure['runtime_drop_missing']),
        fixed1001701=dict(original_flag_count=10,current_rejection=rejects['1001701']['reason'],detached_compile_success=True)),ensure_ascii=False,indent=2))
if __name__=='__main__':main()
