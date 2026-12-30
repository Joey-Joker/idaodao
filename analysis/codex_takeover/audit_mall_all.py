"""全商城报价、隔离购买事务和道具处理路径清单；不修改角色档。"""
from collections import Counter
from datetime import datetime
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace as NS
import argparse,copy,hashlib,json,struct,tempfile
from unittest.mock import patch
import native_inventory_store as store_io
from gift_catalog import load_catalog,reward_grants
from gift_nonrepeat_rules import SUMMER_MOUNTS,TANGYUN
from gift_welfare_rules import SOURCE as welfare_gift_source
from gift_simple_rules import XIUWEI_LIMIT_SOURCE
from key_box_catalog import load_catalog as key_box_catalog
from native_langwen import catalog as langwen_catalog
from native_bag_expansion import catalog as bag_catalog
from identity_pet_cage_catalog import catalog as pet_cage_catalog
from native_identity_pets import POLICY as pet_adoption_policy
from native_items import NormalItem
from native_mall import Mall
from native_market import Market,QINGMEI_ITEM_POLICIES,DANGJIAN_SHOP,SHELF_ACHIEVEMENTS
from native_mall_catalog import MallCatalog,CatalogError
from achievement_progress import completed
from literal_skill_books import material as book_material
from xinfa_items import book_rules
from wardrobe_achievements import TANGYUN_ACHIEVEMENT,rules as wardrobe_rules
from native_item_effects import RESTORES
from native_item_lifetime import initial_fields as lifetime_fields,SOURCE as lifetime_source
from native_equipment_catalog import legacy_appearance_ids,LEGACY_PATH
from serialized_appearance_catalog import load_items as serialized_appearance_items,SOURCE as serialized_appearance_source
from timed_fashion_catalog import aliases as timed_fashion_aliases,enabled_ids as timed_fashion_ids,SOURCE as timed_fashion_source
from affix_catalog import resources as affix_resources,RULES as affix_rules,UI as affix_ui,LUA as affix_lua,UPGRADE_RULES as affix_upgrades,UPGRADE_POLICIES as affix_upgrade_policies,REFINE_POLICIES as affix_refine_policies
from affix_refine_catalog import resources as refine_resources,candidates as refine_candidates,TABLES as refine_tables,POOLS as refine_pools

HERE=Path(__file__).resolve().parent
DEST=HERE/'static/mall/full_audit_wardrobe_verified_20261118.json'
PURCHASE_DEST=HERE/'static/mall/purchase_audit_wardrobe_20261118.json'
ACTOR=281475032260659
MATERIAL_VERIFICATIONS={HERE/'static/mall/growth_material_verification_20261112.json':'mall-growth-material-transaction-verification-v1',
    HERE/'static/mall/dye_material_verification_20261112.json':'mall-material-transaction-verification-v1',
    HERE/'static/mall/craft_material_verification_20261112.json':'mall-material-transaction-verification-v1',
    HERE/'static/mall/market_material_verification_20261112.json':'mall-material-transaction-verification-v1'}
PET_ITEM_VERIFICATION=HERE/'static/mall/pet_item_verification_20261112.json'
KEY_MATERIAL_VERIFICATION=HERE/'static/mall/key_material_verification_20261112.json'
PET_VARIANT_VERIFICATION=HERE/'static/mall/pet_variant_verification_20261112.json'
MEDAL_RECOVERY_AUDIT=HERE/'static/mall/medal_recovery_audit_20261112.json'
CALENDAR_ITEM_VERIFICATION=HERE/'static/mall/calendar_item_verification_20261112.json'
CURRENCY_GIFT_VERIFICATION=HERE/'static/mall/currency_gift_verification_20261112.json'
SALE_TIME_VERIFICATION=HERE/'static/mall/sale_time_verification_20261112.json'
PROMOTIONS_VERIFICATION=HERE/'static/mall/promotions_verification_20261112.json'
BONUS_GIFT_ROOTS_VERIFICATION=HERE/'static/mall/bonus_gift_roots_verification_20261112.json'
RECOVERED_CACHED_POOL_VERIFICATION=HERE/'static/mall/recovered_cached_pool_verification_20261112.json'
TIMED_CAREER_WEAPON_VERIFICATION=HERE/'static/mall/timed_career_weapon_verification_20261112.json'
CONSUMER_REWARD_VERIFICATION=HERE/'static/mall/consumer_reward_verification_20261112.json'
NONREPEAT_FASHION_VERIFICATION=HERE/'static/mall/nonrepeat_fashion_verification_20261112.json'
QINGMEI_RENAME_VERIFICATION=HERE/'static/mall/qingmei_rename_item_verification_20261118.json'
CHILD_GIFT_VERIFICATION=HERE/'static/mall/child_gift_verification_20261118.json'
AFFIX_BATCH_VERIFICATION=HERE/'static/mall/affix_batch_verification_20261118.json'
PURCHASE_SOURCES=(
    'audit_mall_all.py','native_mall.py','native_mall_catalog.py','achievement_progress.py','mall_purchase_conditions.py','native_purchase_store.py',
    'native_inventory_store.py','native_items.py','mall_protocol.py','mall_period_policy.py',
    'mall_sale_time.py','mall_promotions.py','native_item_lifetime.py','native_equipment_catalog.py',
    'serialized_appearance_catalog.py','timed_fashion_catalog.py','gift_nonrepeat_rules.py','gift_weighted_rules.py',
    'gift_decoded_cached_rules.py','native_item_effects.py',
    'native_ship_refit.py','native_ship_parts.py','native_ship_owner.py',
    'native_role_face.py','native_role_store.py','native_item_cooldowns.py','career_session.py',
    'gender_session_rules.py','npc_terrain.py','native_social.py','native_raid_team.py','native_solo_team.py',
    'native_career_public_combat.py','native_dungeon_units.py','native_gameplay.py','career_profiles.py',
    'native_entry_skills.py','fashion_youyu_cast.py',
    'native_fashion_summons.py','native_starlight_summons.py','native_fashion_spatial_cast.py',
    'static/npc/terrain_bridge.js','static/learning/status_disguise_reader.js',
    'static/learning/status_battle_reader.js','static/learning/status_water_reader.js',
    'static/mall/gender_disguise_guard_expansion_20261127.json',
    'static/mall/gender_disguise_guard_owner_20261127.json',
    'static/mall/original_ship_hulls_20261121.json',
    'static/mall/original_ship_part_items_20261121.json','static/mall/ship_sail_refit_original_contract_20261121.json',
    'gift_catalog.py','gift_simple_rules.py','gift_pity_rules.py','select_gift_catalog.py','static/gifts/select_gift_catalog.json',
    'native_fitting_lottery.py','fitting_lottery_state.py','static/fitting_lottery/market_draw_original_20261118.json',
    'static/mall/general_item_resources_20261112/all_item_policies_39654.json',
    'static/mall/catalog.json','static/mall/item_catalog.json','static/mall/item_lifetimes.json',
    'static/mall/sale_windows_20261112.json','static/mall/mall_activity_ticket_sale_20261120.json',
    'static/mall/commodity_promotions_20261112.json',
    'static/mall/tianji_season_sale_20261118.json',
    'static/equipment/legacy_timed_appearances.json','static/mall/timed_fashion_aliases.json',
    'static/gifts/item_gift_rows.json','static/mall/original_resource_audit_20261111.json',
    'fashion_advance_catalog.py','static/mall/fashion_advance_original_growth_20261119.json',
    'static/mall/fashion_advance_original_reward_sources_20261119.json',
    'static/mall/fashion_resources/fashion_catalog.json','static/mall/wardrobe_purchase_rules_20261118.json')

def request(cid,count,total,currency):
    body=struct.pack('>BiiiiB',0,1,cid,count,total,currency)+bytes(5)+struct.pack('>ii',-1,0)
    return struct.pack('>IIIIQI',28+len(body),0x3a6b,0,1,ACTOR,0x3a6b)+body

def totals(items):
    result=Counter()
    for i in items:result[i.template_id,i.flags]+=getattr(i,'count',1)
    return result

def _audit_main(write_targets):
    parser=argparse.ArgumentParser()
    scope=parser.add_mutually_exclusive_group()
    scope.add_argument('--usage-only',action='store_true',help='更新使用路径并引用已有购买实测报告。')
    scope.add_argument('--purchase-only',action='store_true',help='只执行全目录购买验证，不等待其他道具验证报告。')
    parser.add_argument('--purchase-report',type=Path,default=PURCHASE_DEST,help='供 --usage-only 引用的购买实测报告。')
    args=parser.parse_args()
    destination=HERE/'static/mall/usage_audit_20261111.json'if args.usage_only else DEST
    purchase_hashes={str(Path(n)):hashlib.sha256((HERE/n).read_bytes()).hexdigest()for n in PURCHASE_SOURCES}
    catalog=MallCatalog()
    products=[];transactions=Counter();failures=[]
    savepaths=[HERE/name for name in ('offline_roles.json','offline_inventory.json',
               'offline_inventory.mall.json','offline_inventory.migration.json') if (HERE/name).exists()]
    savepaths.extend(HERE.glob('role_inventory_*.mall.json'))
    before={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in savepaths}
    purchase_validation=dict(mode='executed_this_run')
    if args.usage_only:
        previous_raw=args.purchase_report.read_bytes();previous=json.loads(previous_raw)
        if previous['schema'] not in ('tianya-mall-purchase-audit-v1','tianya-full-mall-audit-v1'):
            raise ValueError('Invalid mall purchase report')
        if previous['failures']:
            raise ValueError('购买报告包含未解决异常')
        # Reuse only the immutable product rows for the reachability graph.
        # The retained purchase results keep their original source identities.
        for name in('native_mall_catalog.py','mall_sale_time.py','mall_promotions.py','static/mall/commodity_promotions_20261112.json','static/mall/sale_windows_20261112.json','static/mall/catalog.json','static/mall/item_catalog.json',
                    'static/mall/item_lifetimes.json','native_equipment_catalog.py','static/equipment/legacy_timed_appearances.json',
                    'timed_fashion_catalog.py','static/mall/timed_fashion_aliases.json'):
            key=str(Path(name))
            if purchase_hashes[key]!=previous['source_hashes'][key]:
                raise ValueError('购买目录已改变，须先重跑完整审计：'+name)
        products=previous['product_details'];transactions=Counter(previous['purchase_transactions']);failures=previous['failures']
        current_purchase=previous['schema']=='tianya-mall-purchase-audit-v1'
        if current_purchase:
            for name,digest in purchase_hashes.items():
                if name!='audit_mall_all.py' and previous['source_hashes'].get(name)!=digest:
                    raise ValueError('购买依赖已改变，须先重跑购买验证：'+name)
        purchase_validation=dict(mode='reused_current_purchase_run'if current_purchase else'retained_historical_run',
            report=str(args.purchase_report.resolve()),
            report_sha256=hashlib.sha256(previous_raw).hexdigest(),source_hashes=previous['source_hashes'],
            note='购买结果引用独立实测，购买依赖哈希与当前一致。'if current_purchase else'购买结果引用原完整实测及当时的源哈希。')
    else:
        with tempfile.TemporaryDirectory(prefix='tianya_mall_audit_')as temp:
            owner=NS(actor=ACTOR,save_path=Path(temp)/'audit.json',bag=NS(items={},effect_handler=NS(
                powers={0:(280,280),1:(500,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
            mall=Mall(owner,'audit',lambda *a,**kw:None,catalog=catalog,
                      wallets=dict(points=1000000000,bound_points=1000000000,score=1000000000),
                      role=dict(level=200,model='00000001',career=0),rally_available=True)
            baseline=copy.deepcopy(mall.store.state)
            for p in catalog.products.values():
                unit=0 if p['is_free']else p['discount']if p['use_discount']else p['price']
                promotion=catalog.promotions.get(p['id']);first=promotion.get('first')if promotion else None
                attached=[]
                if promotion:
                    for field,quantity,mode in(('bonus_item','bonus_count','per_quantity'),('first_bonus_item','first_bonus_count','first_buy_once')):
                        if promotion[field]:attached.append(dict(template_id=promotion[field],count=promotion[quantity],mode=mode))
                row=dict(id=p['id'],name=p['item_name'],visible=bool(p['show_in_store']and p['show_in_store_client']),
                         items=p['items'],attached_items=attached,unit_price=unit,first_unit_price=first['price']if first else None,currency=p['currency_id'])
                try:catalog.quote(dict(commodity_id=p['id'],count=1,price=first['price']if first else unit,price_type=p['currency_id']),
                                  level=mall.role['level'],role_model=mall.role['model'],first_buy=True,
                                  completed_achievements=completed(baseline),rally_available=mall.rally_available)
                except CatalogError as e:row.update(purchase='rejected_before_charge',reason=str(e))
                else:
                    row['purchase']='quote_supported';row['checks']=[]
                    for count in (1,3):
                        mall.store.state=copy.deepcopy(baseline);mall._restore();mall.nonce=f'audit-{p["id"]}-{count}'
                        total=unit*count if first is None else first['price']+unit*(count-1)
                        packet=request(p['id'],count,total,p['currency_id'])
                        old=mall.store.path.read_bytes()if mall.store.path.exists()else None
                        try:
                            replies=mall.handle_request(0x3a6b,packet)
                            reply=next(r for r in replies if int.from_bytes(r[4:8],'big')==0x3a6c)
                            error=struct.unpack_from('>i',reply,12)[0]
                            if error:
                                assert error in(-68524,-68527,-68530),(p['id'],count,error)
                                assert mall.store.state==baseline
                                assert (mall.store.path.read_bytes()if mall.store.path.exists()else None)==old
                                row['checks'].append(dict(count=count,status='business_rule_rejected',error=error))
                                transactions['expected_rejection']+=1;continue
                            currency={0:'points',1:'bound_points',2:'score'}[p['currency_id']]
                            assert mall.store.state.wallets[currency]==baseline.wallets[currency]-total
                            expected=Counter()
                            for i in p['items']:expected[i['template_id'],int(bool(p['bound']))]+=i['count']*count
                            for i in attached:expected[i['template_id'],int(bool(p['bound']))]+=i['count']*(count if i['mode']=='per_quantity'else 1)
                            assert totals(mall.store.state.items)==expected
                            saved=mall.store.path.read_bytes();decoded=mall.store._decode(json.loads(saved));mall.store._validate(decoded)
                            assert totals(decoded.items)==expected and decoded.wallets==mall.store.state.wallets
                            mall.handle_request(0x3a6b,packet)
                            assert mall.store.path.read_bytes()==saved
                            row['checks'].append(dict(count=count,status='debit_deliver_reload_retry_pass'))
                            transactions['passed']+=1
                        except (AssertionError,ValueError)as e:
                            failures.append(dict(product=p['id'],count=count,error=type(e).__name__+': '+str(e)))
                            row['checks'].append(dict(count=count,status='failed'));transactions['failed']+=1
                products.append(row)
                if len(products)%500==0:print('audited products',len(products),flush=True)
    if args.purchase_only:
        changed=[n for n,h in purchase_hashes.items() if hashlib.sha256((HERE/n).read_bytes()).hexdigest()!=h]
        if changed:
            raise ValueError('购买审计期间源文件发生变化：'+', '.join(changed))
        from native_purchase_store import VERSION
        after={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in savepaths}
        doc=dict(schema='tianya-mall-purchase-audit-v1',store_version=VERSION,
            fixture_role=dict(level=mall.role['level'],gender=int(mall.role['model'],16),career=mall.role['career']),
            products=len(products),product_counts=dict(Counter(r['purchase']for r in products)),
            purchase_transactions=dict(transactions),failures=failures,product_details=products,
            source_hashes=purchase_hashes,character_saves_opened_read_only=True,character_hashes_stable=before==after,
            inventory_write_scope=dict(enforced_system_temp=True,destinations=sorted(write_targets)))
        PURCHASE_DEST.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
        print(json.dumps({k:v for k,v in doc.items()if k not in('product_details','source_hashes')},ensure_ascii=False))
        if failures:raise SystemExit(1)
        return
    gifts=load_catalog();bags=bag_catalog();key_boxes=key_box_catalog();langwen=langwen_catalog()['items']
    books=book_material()['books'];xinfa=book_rules()
    fashion=json.loads((HERE/'static/mall/fashion_resources/fashion_catalog.json').read_bytes())
    rows=json.loads((HERE/'static/gifts/item_gift_rows.json').read_bytes())['items']
    with tempfile.TemporaryDirectory(prefix='tianya_mall_consumer_')as temp:
        owner=NS(actor=ACTOR,save_path=Path(temp)/'consumer.json',bag=NS(items={},effect_handler=NS(
            powers={0:(280,280),1:(500,500)},ready_at={},clock=lambda:100.)),transfers=NS(stack_limits={}))
        consumer_market=Market(Mall(owner,'consumer',lambda *a,**kw:None,catalog=catalog),'consumer',lambda *a,**kw:None)
        wallet_consumers={'langwen_smelt_points':[dict(shop_id=4226,shelf_id=sid,template_id=offer.template_id,
            count=offer.pack_count,cost=offer.unit_price,personal_limit=offer.purchase_limit,
            refresh_mode=consumer_market.catalog['shelves'][str(sid)]['source']['refresh_mode'],
            refresh_parameter=consumer_market.catalog['shelves'][str(sid)]['source']['refresh_parameter'])for sid,offer in consumer_market.offers.items()
            if sid in consumer_market.catalog['shops']['4226']['shelf_ids']and offer.currency=='langwen_smelt_points'],
            'qingmei_tokens':[dict(shop_id=6001,shelf_id=sid,template_id=offer.template_id,
                count=offer.pack_count,cost=offer.unit_price,personal_limit=offer.purchase_limit,min_level=31,
                refresh_mode=consumer_market.catalog['shelves'][str(sid)]['source']['refresh_mode'],
                refresh_parameter=consumer_market.catalog['shelves'][str(sid)]['source']['refresh_parameter'])
                for sid,offer in consumer_market.offers.items()
                if sid in consumer_market.catalog['shops']['6001']['shelf_ids']and offer.currency=='qingmei_tokens'],
            'dangjian':[dict(shop_id=DANGJIAN_SHOP,shelf_id=sid,template_id=offer.template_id,
                count=offer.pack_count,cost=offer.unit_price,personal_limit=offer.purchase_limit,
                achievement=SHELF_ACHIEVEMENTS.get(sid),
                refresh_mode=consumer_market.catalog['shelves'][str(sid)]['source']['refresh_mode'])
                for sid,offer in consumer_market.offers.items()
                if sid in consumer_market.catalog['shops'][str(DANGJIAN_SHOP)]['shelf_ids']and offer.currency=='dangjian']}
    material_consumers={};material_evidence={};material_products={};material_inputs={};fragment_consumers={}
    for proof_path,schema in MATERIAL_VERIFICATIONS.items():
        material_proof=json.loads(proof_path.read_bytes())
        if material_proof['schema']!=schema:raise ValueError('Invalid material verification')
        for name,digest in material_proof['source_hashes'].items():
            if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Material verification source changed: '+name)
        fragment_consumers.update(material_proof.get('fragment_proofs',{}))
        for case in material_proof['cases']:
            if case['system']=='equipment_growth':
                grants=[dict(template_id=case['template_id'],count=case['result']['used'])]
                details=dict(system='equipment_growth',action=case['action'],slot=case['slot'])
            else:
                grants=case['materials']
                details=dict(system=case['system'],action=case['action'],value=case['value'],source=case['source'])
            for material in grants:
                tid=material['template_id'];target=material_consumers.setdefault(tid,[])
                consumer=dict(details,count=material['count'])
                if consumer not in target:target.append(consumer)
                evidence=material_evidence.setdefault(tid,[]);name=proof_path.relative_to(HERE).as_posix()
                if name not in evidence:evidence.append(name)
                if case['system']in('identity_craft','market_exchange'):
                    material_products.setdefault(tid,set()).update(p['template_id']for p in case['products'])
                    material_inputs.setdefault(tid,set()).update(g['template_id']for g in grants)
    pet_proof=json.loads(PET_ITEM_VERIFICATION.read_bytes())
    if pet_proof['schema']!='mall-pet-item-transaction-verification-v1':raise ValueError('Invalid pet item verification')
    for name,digest in pet_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Pet item verification source changed: '+name)
    pet_items={str(rule['template_id']):rule for rule in pet_proof['rules'].values()}
    key_proof=json.loads(KEY_MATERIAL_VERIFICATION.read_bytes())
    if key_proof['schema']!='mall-key-material-transaction-verification-v1':raise ValueError('Invalid key material verification')
    for name,digest in key_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Key material verification source changed: '+name)
    variant_proof=json.loads(PET_VARIANT_VERIFICATION.read_bytes())
    if variant_proof['schema']!='mall-pet-variant-adoption-verification-v1':raise ValueError('Invalid pet variant verification')
    for name,digest in variant_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Pet variant verification source changed: '+name)
    medal_audit=json.loads(MEDAL_RECOVERY_AUDIT.read_bytes())
    if medal_audit['schema']!='original-medal-unlock-recovery-audit-v1'or medal_audit['runtime_enabled']is not False:
        raise ValueError('Invalid medal recovery audit')
    for name,digest in medal_audit['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Medal recovery source changed: '+name)
    calendar_proof=json.loads(CALENDAR_ITEM_VERIFICATION.read_bytes())
    if calendar_proof['schema']!='mall-calendar-item-transaction-verification-v1':raise ValueError('Invalid calendar item verification')
    for name,digest in calendar_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Calendar item verification source changed: '+name)
    currency_proof=json.loads(CURRENCY_GIFT_VERIFICATION.read_bytes())
    if currency_proof['schema']!='mall-currency-gift-transaction-verification-v1':raise ValueError('Invalid currency gift verification')
    for name,digest in currency_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Currency gift verification source changed: '+name)
    dunwu_proof=currency_proof['items']['2490097']['dunwu_consumer']
    from verify_mall_currency_gifts import mall_role_wiring
    if mall_role_wiring()!=currency_proof['role_wiring']:raise ValueError('Mall current-role binding changed')
    sale_proof=json.loads(SALE_TIME_VERIFICATION.read_bytes())
    if sale_proof['schema']!='mall-sale-time-transaction-verification-v1':raise ValueError('Invalid sale-time verification')
    for name,digest in sale_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Sale-time verification source changed: '+name)
    promotion_proof=json.loads(PROMOTIONS_VERIFICATION.read_bytes())
    if promotion_proof['schema']!='mall-promotions-transaction-verification-v1':raise ValueError('Invalid promotion verification')
    for name,digest in promotion_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Promotion verification source changed: '+name)
    bonus_proof=json.loads(BONUS_GIFT_ROOTS_VERIFICATION.read_bytes())
    if bonus_proof['schema']!='mall-bonus-gift-roots-transaction-verification-v1':raise ValueError('Invalid bonus gift root verification')
    for name,digest in bonus_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Bonus gift root verification source changed: '+name)
    cached_proof=json.loads(RECOVERED_CACHED_POOL_VERIFICATION.read_bytes())
    if cached_proof['schema']!='mall-recovered-cached-pool-transaction-verification-v1':raise ValueError('Invalid recovered cached pool verification')
    for name,digest in cached_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Recovered cached pool verification source changed: '+name)
    weapon_proof=json.loads(TIMED_CAREER_WEAPON_VERIFICATION.read_bytes())
    if weapon_proof['schema']!='mall-timed-career-weapon-transaction-verification-v1':raise ValueError('Invalid timed career weapon verification')
    for name,digest in weapon_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Timed career weapon verification source changed: '+name)
    consumer_proof=json.loads(CONSUMER_REWARD_VERIFICATION.read_bytes())
    if consumer_proof['schema']!='mall-consumer-reward-transaction-verification-v1':raise ValueError('Invalid consumer reward verification')
    for name,digest in consumer_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Consumer reward verification source changed: '+name)
    nonrepeat_proof=json.loads(NONREPEAT_FASHION_VERIFICATION.read_bytes())
    if nonrepeat_proof['schema']!='mall-nonrepeat-fashion-transaction-verification-v1':raise ValueError('Invalid nonrepeat fashion verification')
    for name,digest in nonrepeat_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Nonrepeat fashion verification source changed: '+name)
    rename_proof=json.loads(QINGMEI_RENAME_VERIFICATION.read_bytes())
    if rename_proof['schema']!='mall-qingmei-rename-item-verification-v1':raise ValueError('Invalid Qingmei rename verification')
    for name,digest in rename_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Qingmei rename verification source changed: '+name)
    child_gift_proof=json.loads(CHILD_GIFT_VERIFICATION.read_bytes())
    if child_gift_proof['schema']!='mall-child-gift-verification-v1':raise ValueError('Invalid child gift verification')
    for name,digest in child_gift_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Child gift verification source changed: '+name)
    batch_proof=json.loads(AFFIX_BATCH_VERIFICATION.read_bytes())
    if batch_proof['schema']!='mall-affix-batch-verification-v1':raise ValueError('Invalid batch refine verification')
    for name,digest in batch_proof['source_hashes'].items():
        if hashlib.sha256((HERE/name).read_bytes()).hexdigest()!=digest:raise ValueError('Batch refine verification source changed: '+name)
    batch_templates=set(batch_proof['templates'])
    physical_appearances=serialized_appearance_items()
    pet_cages=pet_cage_catalog()['cages']
    tangyun_book=wardrobe_rules()[TANGYUN_ACHIEVEMENT]['item']
    direct={str(i['template_id'])for p in products for i in [*p['items'],*p['attached_items']]};pending=set(direct);seen=set();items=[];refine_targets={}
    while pending:
        key=pending.pop()
        if key in seen:continue
        seen.add(key);item=catalog.items.get(key,{});r=rows.get(key,{})
        out=dict(id=int(key),name=item.get('name',r.get('name')),direct=key in direct,kind=item.get('kind'))
        if key in catalog.timed_items:out['original_lifetime']=catalog.timed_items[key]
        rule=gifts['items'].get(key)
        if key in bags:
            out.update(use='bag_install_supported'if bags[key]['supported']else'pending_expiry_rule',capacity=bags[key]['capacity'])
        elif key in key_boxes['items']:
            box=key_boxes['items'][key]
            out.update(use='key_box_handler',mode=box['mode'],min_level=box['min_level'],count_limit_id=box['count_limit_id'],
                count_limit=box['count_limit'],policy=box['policy'],keys=box['keys'])
            out['rewards']=sorted({c['template_id']for k in box['keys']for c in k['choices']})
            pending.update(str(tid)for tid in out['rewards'])
            pending.update(str(k['template_id'])for k in box['keys'])
        elif rule:
            out.update(use='gift_rule_supported',mode=rule.get('mode','native_fixed'),min_level=rule['min_level'])
            out.update(consume_source=rule.get('consume_source',True),cooldown_ms=rule['cooldown_ms'],
                cooldown_persistence='同角色Store原子保存，重登恢复剩余冷却')
            if 'binding_token_repair'in rule:out['binding_token_repair']=rule['binding_token_repair']
            if 'binding_token_normalization'in rule:out['binding_token_normalization']=rule['binding_token_normalization']
            if 'weighted_draws'in rule:
                out['policy']=rule['policy']
                out['pools']=[dict(control_id=d['control_id'],batch_scaled=d['batch_scaled'],total_weight=d['total_weight'],
                    **({'refresh_on_exhaustion':True}if d.get('refresh_on_exhaustion')else{}),
                    choices=[dict(drop_id=c['drop_id'],reward_id=c['reward_id'],weight=c['weight'])for c in d['choices']])for d in rule['weighted_draws']]
            if 'cached_pools'in rule:
                out['policy']=rule['policy']
                out['pools']=[dict(pool_id=p['pool_id'],groups=[dict(parcel_index=g['parcel_index'],
                    group_index=g['group_index'],probability=g['probability'],rounds=g['rounds'],
                    total_weight=g['total_weight'],choices=len(g['choices']))for g in p['groups']])for p in rule['cached_pools']]
            if 'wallet_capacity_checks'in rule:out['wallet_capacity_checks']=rule['wallet_capacity_checks']
            if 'required_free_slots'in rule:out['required_free_slots']=rule['required_free_slots']
            grants=reward_grants(rule)
            timed_pending=[]
            for grant in grants:
                try:lifetime_fields(grant['template_id'],0)
                except ValueError:timed_pending.append(grant['template_id'])
            if timed_pending:out.update(use='gift_rule_pending',reason='reward_lifetime_not_recovered',timed_rewards=sorted(set(timed_pending)))
            out['rewards']=sorted({g['template_id']for g in grants});out['wallets']=rule.get('wallet_grants',[])
            if key in currency_proof['items']:
                out.update(currency_verification=currency_proof['items'][key],
                    evidence=CURRENCY_GIFT_VERIFICATION.relative_to(HERE).as_posix(),
                    verification=currency_proof['items'][key].get('verification',
                        '原商城购买、使用到账、原限制、完整6CD、重登重放和磁盘失败均已隔离验证；画面未人工验收'))
            if out['mode']=='native_nonrepeat_fashion' and key in nonrepeat_proof['verified_boxes']:
                verified_box=nonrepeat_proof['verified_boxes'][key]
                out.update(evidence=NONREPEAT_FASHION_VERIFICATION.relative_to(HERE).as_posix(),
                    verification=f"原{verified_box['control_id']}池{verified_box['reward_count']}件奖励，隔离实测购买、开箱、收录、穿戴投影与重载。画面待验收。")
                if int(key)==TANGYUN:
                    out['collection_reward']=dict(achievement_id=TANGYUN_ACHIEVEMENT,template_id=tangyun_book,
                        count=1,full_ensemble_verified=False,verification=nonrepeat_proof['tangyun']['verified'])
                    pending.add(str(tangyun_book))
                elif int(key)==SUMMER_MOUNTS:
                    summer=nonrepeat_proof['summer_mounts']
                    out.update(collection_title=summer['collection_title'],
                        collection_title_verified=summer['collection_title_verified'],verification=summer['verified'])
            pending.update(str(tid)for tid in out['rewards'])
            consumers=[c for currency in {w['currency']for w in out['wallets']}for c in wallet_consumers.get(currency,[])]
            if consumers:
                out['wallet_consumers']=consumers;pending.update(str(c['template_id'])for c in consumers)
        elif key in fragment_consumers:
            out.update(use='xinfa_fragment_consumer_verified',operations=['container9_import','upgrade','mount','profile_projection'],
                verification=fragment_consumers[key],evidence='static/mall/craft_material_verification_20261112.json')
        elif int(key)in pet_cages:
            pet=pet_cages[int(key)]
            out.update(use='native_pet_cage_handler',pet_id=pet['pet_id'],gender_rule=pet['gender_rule'],
                min_level=pet['raw']['min_level'],max_level=pet['raw']['max_level'],
                condition='原宠物背包容量、当前角色场景及单次使用限制',policy=pet_adoption_policy,
                verification='原PetTable关联物品和完整脚本匹配；既有原子领养处理器，游戏画面未逐件验收')
            if pet.get('join')=='explicit_variant_script':
                out.update(use='pet_adoption_supported_passive_effects_pending',
                    verification='原精确物品脚本、领养扣物品、宠物记录、冷重登、重放及磁盘失败回滚已验证；附属技能消费者和游戏画面仍待验收',
                    canonical_associated_template=pet['canonical_associated_template'],
                    skill_consumers_pending=variant_proof['items'][key]['positive_skill_ids'],
                    evidence=PET_VARIANT_VERIFICATION.relative_to(HERE).as_posix())
        elif int(key)in books:
            out['use']='literal_skill_book_handler'
            if int(key)==tangyun_book:
                out.update(use='literal_skill_book_ensemble_pending',learns=books[tangyun_book]['learns'],
                    pending_operations=['ensemble_cast','ensemble_join','ensemble_play'],
                    evidence=NONREPEAT_FASHION_VERIFICATION.relative_to(HERE).as_posix())
        elif int(key)in xinfa:out['use']='xinfa_book_handler'
        elif int(key)in RESTORES:out['use']='restore_handler'
        elif int(key)in langwen:out['use']='langwen_material_handler'
        elif int(key)in affix_resources()['material_ids']:
            out.update(use='affix_quality_material_handler',operations=['card_upgrade_donor'],
                quality_points=affix_resources()['quality_scores'][int(key)],min_level=affix_resources()['open_level'])
        elif int(key)in batch_proof['materials']:
            out.update(use='affix_refine_material_handler',operations=['refine','batch_refine'],
                evidence=AFFIX_BATCH_VERIFICATION.relative_to(HERE).as_posix())
        elif key in affix_resources()['items']and not affix_resources()['items'][key]['isMaterialAffix']:
            card=affix_resources()['items'][key]
            out.update(use='affix_mount_unmount_upgrade_handler'if card['OutputItem']else'affix_mount_unmount_refine_handler'if card['iType']==0 else'affix_mount_unmount_only',operations=['mount','unmount','replace','attribute_apply'],
                min_level=affix_resources()['open_level'],parts=card['AllowEquipPosArray'],slots=card['AllowPosArray'],
                attribute_id=card['iAffixAttrId'],pending_operations=['batch_refine']if card['iType']==0 else[])
            if card['iType']==0:
                if out['id']in batch_templates:
                    out['operations']+=['batch_refine','batch_refine_select','batch_refine_clear','batch_refine_query']
                    out.update(pending_operations=[],batch_refine_game_window_verified=False,
                        batch_refine_evidence=AFFIX_BATCH_VERIFICATION.relative_to(HERE).as_posix())
                stage=refine_resources()['stages'][card['QualityLv']];key=(tuple(card['AllowEquipPosArray']),card['QualityLv'])
                if key not in refine_targets:
                    level=max(s['player_level']for s in refine_resources()['stages'].values());pools=refine_candidates(card,level)
                    grades={o['level']for o in stage['outcomes']if o['weight']}if stage['level']<=9 else set()
                    grades.add(stage['level']+1)
                    refine_targets[key]=sorted({choice['template_id']for grade in grades for prefix in pools.get(grade,[])for choice in prefix['choices']})
                out['operations']+=['refine','confirm_refine','query_luck'];out['refine_rewards']=refine_targets[key]
                out['refine_material']=dict(template_id=stage['material_id'],count=stage['material_count'],luck_limit=stage['luck_limit'])
                out['refine_policy']='原等级、前缀和变体权重的分层离线抽取，按原XI_LIAN_INFO记录幸运值。批量依序复用单次规则。'
                pending.update(map(str,out['refine_rewards']))
            if card['OutputItem']:
                out['operations'].append('card_upgrade');out['upgrade']=dict(template_id=card['OutputItem'],silver_cost=card['iCostMoney'],
                    required_quality=card['iCondQuality'],quality_metric='EquipAdditional.nResetQuality',
                    max_material_units=min(card['iCondMaxItemNum'],card['upgradeCostItemMaxCnt']),max_material_stacks=card['upgradeCostItemSlotMaxCnt'],
                    attainable_with_verified_materials=card['iCondQuality']<=max(affix_resources()['quality_scores'].values())*min(card['iCondMaxItemNum'],card['upgradeCostItemMaxCnt']))
                out['rewards']=[card['OutputItem']];pending.add(str(card['OutputItem']))
        elif key in medal_audit['items']:
            medal=medal_audit['items'][key];now=datetime.now().astimezone();calendar_states=set()
            for candidate in medal['date_candidates']:
                start=datetime.fromisoformat(candidate['start']);end=datetime.fromisoformat(candidate['end'])
                calendar_states.add('not_started'if now<start else'ended'if now>=end else'active')
            out.update(use='medal_unlock_needs_backend_verification',season_id=medal['season_id'],medal_id=medal['medal_id'],
                tier=medal['tier'],min_level=medal['min_level'],
                calendar_state=next(iter(calendar_states))if len(calendar_states)==1 else'candidate_dates_disagree',
                date_candidates=medal['date_candidates'],missing_reward_payloads=medal['missing_decoded_reward_payloads'],
                evidence=MEDAL_RECOVERY_AUDIT.relative_to(HERE).as_posix(),
                verification='原赛季/等级表、23组协议和81个原奖励包已核对；奖励解码与1200条独立快照一致。日期候选未确定使用哪套，解锁/经验/持久化/发奖尚未实现，不计为可用')
        elif key==str(rename_proof['item']):
            out.update(use='child_rename_material_consumer_verified',shop_id=rename_proof['shop'],shelf_id=rename_proof['shelf'],
                evidence=QINGMEI_RENAME_VERIFICATION.relative_to(HERE).as_posix(),verification=rename_proof['scope'])
        elif key in child_gift_proof['items']:
            gift=child_gift_proof['items'][key]
            out.update(use='child_gift_consumer_partially_verified',verification=gift['verification'],
                pending_operations=gift['pending_operations'],evidence=CHILD_GIFT_VERIFICATION.relative_to(HERE).as_posix())
        elif key==str(dunwu_proof['template_id']):
            out.update(use='market_exchange_material_consumer_verified',consumers=[dunwu_proof],
                evidence=CURRENCY_GIFT_VERIFICATION.relative_to(HERE).as_posix(),
                verification='荡剑币所得100张券经原4287货架兑换顿悟礼，开出的残篇已收藏并经重登验证。')
            pending.add(str(dunwu_proof['reward']))
        elif key in calendar_proof['items']:
            calendar_item=calendar_proof['items'][key]
            out.update(use='calendar_item_consumer_verified'if calendar_item['status']=='verified'else'calendar_item_partially_verified',
                mode=calendar_item['mode'],verification=calendar_item,
                evidence=CALENDAR_ITEM_VERIFICATION.relative_to(HERE).as_posix())
        elif key in key_proof['consumers']:
            out.update(use='key_material_consumer_verified',consumers=key_proof['consumers'][key],
                verification='原9种钥匙盒、原掉落区间两端、绑定、共享限次、重登、重放及保存失败回滚已验证；产物继续按自身用途分类',
                evidence=KEY_MATERIAL_VERIFICATION.relative_to(HERE).as_posix())
        elif key in pet_items:
            rule=pet_items[key]
            out.update(use='pet_item_consumer_verified',mode=rule['mode'],amount=rule['type_param'],
                request=rule['request'],evidence=PET_ITEM_VERIFICATION.relative_to(HERE).as_posix(),
                verification='原口粮/续命请求、扣物品及状态保存、重登、重放、失败回滚和104格临时角色副本已验证；游戏画面待验收',
                lifetime_policy=pet_proof['clock_policy'])
        elif int(key)in material_consumers:
            consumers=material_consumers[int(key)];exchange=all(c['system']=='market_exchange'for c in consumers)
            out.update(use='market_exchange_material_consumer_verified'if exchange else'growth_material_consumer_verified',consumers=consumers,
                verification='每种材料至少一条原请求已验证扣料、对应成长或颜色状态、重登、重放和磁盘失败回滚；不表示所有用途、目标等级或游戏画面均已验收',
                evidence=material_evidence[int(key)])
            if exchange:out['verification']='原货架开店/兑换、扣料、原产物数量和绑定、全存档其他状态、冷重登、重放、保存失败回滚和缺料已验证；产物自身后续用途单独分类'
            if int(key)in material_products:
                out.update(rewards=sorted(material_products[int(key)]),related_materials=sorted(material_inputs[int(key)]))
                if any(c['system']=='identity_craft'for c in consumers):out['craft_policy']='offline-original-cost-weighted-base-craft-v1'
                pending.update(str(i)for i in [*out['rewards'],*out['related_materials']])
        elif len(fashion['by_item'].get(key,[]))==1 and 0<fashion['by_item'][key][0]<10000:
            out['use']='fashion_collect_handler'
        elif key in gifts['unsupported']:
            out.update(use='gift_rule_pending',reason=gifts['unsupported'][key]['reason'],script=r.get('other_effect'))
        elif item.get('ext_param_type')in(13,36):out['use']='cultivation_import_restricted'
        elif int(key)in timed_fashion_ids():
            alias=timed_fashion_aliases()[key]
            out.update(use='timed_fashion_collect_handler',fashion_id=alias['fashion_id'],canonical_template=alias['canonical_template'],
                positions=alias['positions'],fashion_kind=alias['kind'],legacy_physical_compatibility=int(key)in legacy_appearance_ids(),
                lifetime='首次成功收藏后持续原时长；旧已启动物品保留原截止秒；重登不重置，到期移除有效穿戴视图',
                verification='原资源功能字段等价的离线兼容映射；临时档收藏/原模型投影/重载/到期已测，游戏画面待真人确认')
        elif key in physical_appearances:
            physical=physical_appearances[key]
            out.update(use='timed_physical_appearance_consumer_verified',positions=physical['allowed_slots'],
                duration=physical['expire_duration'],binding=physical['binding'],career_demand=physical['martial_art_demand'],
                lifetime='首次成功穿戴启动30天USE；卸下、重穿、换页与重登不重置，到期清除原物理外观',
                evidence=TIMED_CAREER_WEAPON_VERIFICATION.relative_to(HERE).as_posix(),
                verification='原14门派双武器、两种来源绑定、两装备页、原Avatar模板投影及保存回滚均已隔离验证；游戏画面未验收')
        elif item.get('kind')=='equipment':out['use']='equipment_handler_needs_item_verification'
        elif any(r.get(f)for f in('other_effect','skill','quest','reward_id','use_rewards','gift_drop_ctrl','preprocess','client_effect','extra_type')):
            out.update(use='other_effect_needs_verification',script=r.get('other_effect'))
        else:out['use']='material_or_other_consumer_needs_verification'
        items.append(out)
    after={str(p):hashlib.sha256(p.read_bytes()).hexdigest()for p in savepaths}
    doc=dict(schema='tianya-mall-usage-audit-v1'if args.usage_only else'tianya-full-mall-audit-v1',purchase_validation=purchase_validation,products=len(products),direct_items=len(direct),reachable_items=len(items),
        product_counts=dict(Counter(r['purchase']for r in products)),purchase_transactions=dict(transactions),
        item_counts=dict(Counter(r['use']for r in items)),failures=failures,
        character_saves_opened_read_only=True,character_hashes_stable=before==after,
        inventory_write_scope=dict(enforced_system_temp=True,destinations=sorted(write_targets)),
        product_details=products,item_details=sorted(items,key=lambda r:r['id']),
        source_hashes={str(p.relative_to(HERE)):hashlib.sha256(p.read_bytes()).hexdigest()for p in(
            HERE/'native_mall_catalog.py',HERE/'mall_sale_time.py',HERE/'mall_promotions.py',HERE/'static/mall/commodity_promotions_20261112.json',HERE/'static/mall/sale_windows_20261112.json',HERE/'native_purchase_store.py',HERE/'native_mall.py',
            HERE/'native_item_lifetime.py',lifetime_source,HERE/'native_equipment_catalog.py',LEGACY_PATH,
            HERE/'native_equipment.py',HERE/'equipment_attributes.py',HERE/'role_fashion_projection.py',
            HERE/'native_fashion.py',HERE/'fashion_expiry.py',HERE/'timed_fashion_catalog.py',timed_fashion_source,
            HERE/'native_fashion_dye.py',HERE/'native_fashion_mount.py',HERE/'native_mount_status.py',HERE/'native_mount_flight.py',
            HERE/'native_career_speed_owner.py',HERE/'native_entry_runtime.py',HERE/'native_entry_world.py',
            HERE/'native_mount_speed_resources.py',HERE/'static/movement/mount_equipment_catalog.json',
            HERE/'literal_skill_books.py',
            HERE/'audit_mall_all.py',*MATERIAL_VERIFICATIONS,PET_ITEM_VERIFICATION,KEY_MATERIAL_VERIFICATION,PET_VARIANT_VERIFICATION,MEDAL_RECOVERY_AUDIT,CALENDAR_ITEM_VERIFICATION,CURRENCY_GIFT_VERIFICATION,
            HERE/'verify_mall_calendar_items.py',
            HERE/'verify_mall_market_materials.py',HERE/'verify_mall_key_materials.py',HERE/'verify_mall_craft_materials.py',HERE/'verify_mall_dye_materials.py',HERE/'verify_mall_growth_materials.py',HERE/'native_market.py',HERE/'static/market/market_catalog.json',
            HERE/'static/mall/langwen_exchange_item_policies_20261111.json',QINGMEI_ITEM_POLICIES,
            HERE/'static/mall/langwen_weekly_item_policies_20261111.json',HERE/'fitting_lottery_shop.py',
            HERE/'fitting_lottery_shop_protocol.py',
            HERE/'native_gifts.py',HERE/'gift_catalog.py',HERE/'gift_simple_rules.py',
            HERE/'gift_cooldowns.py',HERE/'gift_reusable_rules.py',
            HERE/'gift_gender_rules.py',HERE/'gift_equipment_rules.py',HERE/'gift_weighted_rules.py',HERE/'gift_cached_random_rules.py',HERE/'gift_fitting_rules.py',
            HERE/'gift_decoded_cached_rules.py',HERE/'static/gifts/recovered_cached_pools_20261112.json',
            BONUS_GIFT_ROOTS_VERIFICATION,RECOVERED_CACHED_POOL_VERIFICATION,
            HERE/'serialized_appearance_catalog.py',serialized_appearance_source,TIMED_CAREER_WEAPON_VERIFICATION,
            HERE/'gift_career_rules.py',HERE/'static/gifts/timed_career_gift_catalog_20261112.json',
            HERE/'gift_reward_roots.py',HERE/'static/gifts/consumer_reward_roots_20261112.json',CONSUMER_REWARD_VERIFICATION,
            HERE/'gift_nonrepeat_rules.py',HERE/'verify_mall_nonrepeat_fashion.py',NONREPEAT_FASHION_VERIFICATION,
            HERE/'static/gifts/nonrepeat_original_contracts_20261112.json',
            HERE/'native_children.py',HERE/'child_protocol.py',HERE/'child_state.py',QINGMEI_RENAME_VERIFICATION,CHILD_GIFT_VERIFICATION,
            HERE/'gift_welfare_rules.py',welfare_gift_source,XIUWEI_LIMIT_SOURCE,
            HERE/'native_key_boxes.py',HERE/'key_box_catalog.py',HERE/'key_box_protocol.py',HERE/'career_session.py',
            HERE/'native_identity_cook_boxes.py',HERE/'native_langwen.py',
            HERE/'identity_pet_cage_catalog.py',HERE/'identity_pet_cage_extension.py',HERE/'identity_hunting_pet_catalog.py',
            HERE/'native_identity_pets.py',HERE/'identity_hunting_pet_protocol.py',HERE/'native_identity.py',HERE/'identity_transaction.py',
            HERE/'native_identity_pet_items.py',HERE/'identity_pet_item_protocol.py',HERE/'pet_lifetime.py',HERE/'static/identity/pet_item_native_audit_20261112.json',
            HERE/'static/identity/hunting_pet_table_2326834306.xml',
            HERE/'native_affix.py',HERE/'affix_catalog.py',HERE/'affix_protocol.py',
            HERE/'native_affix_refine.py',HERE/'affix_refine_catalog.py',HERE/'native_cultivation.py',AFFIX_BATCH_VERIFICATION,
            HERE/'affix_card_item.py',HERE/'native_items.py',HERE/'native_inventory_transfer.py',
            HERE/'native_inventory_store.py',HERE/'native_inventory_discard.py',HERE/'native_bag_sort.py',
            HERE/'cultivation_state.py',HERE/'cultivation_adapters.py',HERE/'native_growth_profile.py',
            affix_rules,affix_ui,affix_lua,affix_upgrades,affix_upgrade_policies,*affix_refine_policies,refine_tables,refine_pools,
            HERE/'static/affix/refine_original_rule_text_proof_20261112.json',HERE/'static/affix/assemble_lua_source_proof_20261112.json',
            HERE/'static/attributes/field_metadata.json',HERE/'static/xinfa/additional_attribute_rows.json',
            HERE/'static/mall/original_resource_audit_20261111.json',HERE/'static/mall/catalog.json',
            HERE/'static/mall/item_catalog.json',HERE/'static/mall/item_lifetimes.json',HERE/'static/gifts/item_gift_rows.json')},
        attached_rewards_report='static/mall/commodity_extra_rewards_audit_20261112.json',
        scope='历史和下架行也列入；临时角色购买断言覆盖主商品、按数量普通附赠、仅一次首购附赠及原首件价，其余件按普通单价。附赠沿用商品唯一bound标记，是明确离线绑定策略。购买活跃度消费者尚未恢复时扣前拒绝。道具处理路径存在不等于已完成游戏画面验收。')
    destination.write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf8')
    print(json.dumps({k:v for k,v in doc.items()if k not in('product_details','item_details','source_hashes')},ensure_ascii=False,indent=2))

def main():
    original=store_io.atomic_replace;write_targets=set();temporary_root=Path(tempfile.gettempdir()).resolve()
    def replace_temporary(source,target):
        resolved=Path(target).resolve()
        if not resolved.is_relative_to(temporary_root):raise ValueError('商城审计禁止写入临时目录以外的库存：'+str(resolved))
        write_targets.add(str(resolved));return original(source,target)
    with patch.object(store_io,'atomic_replace',side_effect=replace_temporary):_audit_main(write_targets)

if __name__=='__main__':main()
