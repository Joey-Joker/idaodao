"""原始固定物品和已核实货币脚本；只编译完整匹配的调用序列。"""
import json,re,struct
from functools import cache
from pathlib import Path
from gift_catalog import compile_row,reward_grants
from gift_reward_roots import reward_item_roots,consumer_rewards
from island_profit_state import BALANCE_LIMIT_NOTICE,WEEKLY_LIMIT_NOTICE

ROOT=Path(__file__).resolve().parent
CALL=re.compile(r'\s*(AddGoods|LuaAddActorMoney)\(\s*(\d+)\s*,\s*(\d+)\s*(\*\s*GetItemBatchUseCount\(\))?\s*(?:,\s*(true|false|ture|2)\s*)?\)\s*;?\s*')
MONEY={0:'silver',1:'bound_silver',2:'bound_points',13:'shenbing_soul',15:'qingmei_tokens',19:'langwen_smelt_points'}
CAPPED_MONEY={6:('native_money_6',0x80),9:('tiankui',0x98),12:('native_money_12',0xb0),13:('shenbing_soul',0xb8),16:('native_money_16',0xd0),35:('native_money_35',0x168),
              17:('martial_tokens',0xd8),21:('villa_shells',0xf8),23:('partner_tokens',0x108)}
ADDITIONAL_MONEY_GIFTS={
    182446:(21,500,999,'LuaAddActorMoney(21,500*GetItemBatchUseCount(),true)'),
    1801040:(17,100,1,'LuaAddActorMoney(17,100)'),
    1801434:(21,100,1,'LuaAddActorMoney(21,100,false)'),
    2490979:(23,10,1,'LuaAddActorMoney(23,10)'),
    2410269:(11,10000,1,'LuaAddActorMoney(11,10000)'),
    2490343:(11,10000,1,'LuaAddActorMoney(11,10000);'),
    20160010:(9,20,999,'LuaAddActorMoney(9,20*GetItemBatchUseCount(),true)'),
}
VILLA_SHELLS_LIMIT_NOTICE='你的桃源·彩贝限额已达上限无法使用。'
TIANKUI_LIMIT_NOTICE='你天魁币的限额已达上限无法使用。'
ISLAND_PROFIT_GIFT=2490845
DANGJIAN_GIFT=2490097
VOUCHER_SOUL_SOURCE=ROOT/'static/gifts/collection_voucher_currency_source_20261118.json'
MONEY_EXCHANGE_CERTIFICATES=(
    '1001332','1001333','1001888','1001889','1801027','18010050','18031308','20200997','2491550',
)
ORIGINAL_CURRENCY_ONLY_GIFTS=(
    '40103330',
    '1002388',
    '2490011',
    '2490012',
    '2500101',
    '2500102',
    '40102182',
    '40102197',
    '40102214',
    '40103003',
    '1001658',
    '2500005',
    '2500006',
    '20261091',
    '1000805','1000927','1001139','1001589','1001613','1801167','1801742',
    '2460069','2460077','2490198','2490235','11202009','11202012',
    '88605','2410269','2490062','2490343',
    '1082013',
    '150200',
    '20160010',
    '40102122',
    '40102230',
    '2491377','2491378','2491379','2491380','2491381','2491382','2491383','2491384',
)
ORIGINAL_MIN_LEVEL_GIFTS={1002201: 71, 1002203: 73, 1002204: 74, 1002205: 75, 1002206: 70, 1002208: 72, 1002210: 74, 1002212: 70, 1002215: 73, 1002217: 75, 1002207:71,1002211:75,1002213:71}
ORIGINAL_LEVEL_FIXED_BUNDLES={'1001005': ('if CheckActorMinLevel(81) then AddGoods(10701009,3,true);AddGoods(10702009,3,true);AddGoods(10703009,3,true) elseif CheckActorMinLevel(71) then AddGoods(10701008,3,true);AddGoods(10702008,3,true);AddGoods(10703008,3,true) elseif CheckActorMinLevel(61) then AddGoods(10701008,3,true);AddGoods(10702008,3,true);AddGoods(10703008,3,true) elseif CheckActorMinLevel(51) then AddGoods(10701007,4,true);AddGoods(10702007,4,true);AddGoods(10703007,4,true) elseif CheckActorMinLevel(41) then AddGoods(10701007,4,true);AddGoods(10702007,4,true);AddGoods(10703007,4,true) elseif CheckActorMinLevel(1) then AddGoods(10701007,4,true);AddGoods(10702007,4,true);AddGoods(10703007,4,true) end', ((1, 40, ' AddGoods(10701007,4,true);AddGoods(10702007,4,true);AddGoods(10703007,4,true) '), (41, 50, ' AddGoods(10701007,4,true);AddGoods(10702007,4,true);AddGoods(10703007,4,true) '), (51, 60, ' AddGoods(10701007,4,true);AddGoods(10702007,4,true);AddGoods(10703007,4,true) '), (61, 70, ' AddGoods(10701008,3,true);AddGoods(10702008,3,true);AddGoods(10703008,3,true) '), (71, 80, ' AddGoods(10701008,3,true);AddGoods(10702008,3,true);AddGoods(10703008,3,true) '), (81, 255, ' AddGoods(10701009,3,true);AddGoods(10702009,3,true);AddGoods(10703009,3,true) ')))}
ORIGINAL_TIMED_FIXED_BUNDLES=(
    '1001059',
    '1001158',
    '1002035',
    '1801198',
    '2400184',
    '2490261',
    '2490263',
    '3000172',
    '2490190',

    '3000207',
    '88607',
    '1001152',
    '1001008',
    '1001148',
    '1001149',
    '1001150',
    '1001151',
    '1001153',
    '1001154',
    '1001187',
    '1001259',
    '1001260',
    '1001270',
    '1001306',
    '1001307',
    '1001308',
    '1001309',
    '1001310',
    '1001312',
    '1001318',
    '1001320',
    '1001352',
    '1001353',
    '1001354',
    '1001355',
    '1001357',
    '1001359',
    '1001361',
    '1001363',
    '1001364',
    '1001365',
    '1001367',
    '1001368',
    '1001410',
    '1001411',
    '1001416',
    '1801035',
    '1801108',
    '1801181',
    '2400203',
    '2400219',
    '2400228',
    '2400229',
    '2410233',
    '2490252',
    '2490260',
    '2490262',
    '2490264',
    '2490266',
    '2490277',
    '2490280',
    '2490281',
    '2490287',
    '2490292',
    '2490296',
    '2490301',
    '2490304',
    '3000133',
    '3000135',
    '3000170',
    '3000208',
    '3000214',
    '88606',
    '1000600',
    '1001009',
    '1001011',
    '1001319',
    '1001356',
    '1001360',
    '1001362',
    '1001366',
    '1002032',
    '2400204',
    '2410231',
    '2410232',
    '2410237',
    '2420002',
    '2420003',
    '2420030',
    '2420031',
    '2490290',
    '2490293',
    '2490294',
    '2490303',
    '2490822',
    '3000171',
    '1001060',
    '2400185',
    '2400187',
    '2400188',
    '2400189',
    '2490265',
    '1001133',
    '1001157',
    '1001185',
    '1001186',
    '1001190',
    '1001191',
    '1001230',
    '1001231',
    '1001279',
    '1001291',
    '1001311',
    '1001313',
    '1001314',
    '1001315',
    '1001321',
    '1001324',
    '1001412',
    '1001417',
    '2400224',
    '2400226',
    '2400227',
    '2490249',
    '2490250',
    '2490270',
    '2490278',
    '2490288',
    '2490722',
    '2490823',
    '3000206',
    '1000935',
    '1001019',
    '1001168',
    '1001188',
    '1001189',
    '1001358',
    '1001369',
    '1002034',
    '1801197',
    '2400176',
    '2400177',
    '2400179',
    '2400180',
    '2400181',
    '2400182',
    '2460018',
    '2490251',
    '2490295',
    '2490297',
    '2490298',
    '3000134',
    '3000169',
    '3000189',
)
ORIGINAL_MIXED_XIUWEI_BUNDLES={1200031: 'LuaAddActorXiuwei(1000000);LuaAddActorMoney(1,1000000);AddGoods(10701019,250,true);AddGoods(150302,1,true);AddGoods(140102,15,true);AddGoods(530003,100,true);AddGoods(530013,100,true);AddGoods(530023,100,true);AddGoods(530033,100,true);AddGoods(530042,100,true)', 1200032: 'LuaAddActorXiuwei(1000000);LuaAddActorMoney(1,500000);AddGoods(10701019,300,true);AddGoods(140103,2,true);AddGoods(530003,100,true);AddGoods(530013,100,true);AddGoods(530023,100,true);AddGoods(530033,100,true);AddGoods(530042,100,true);AddGoods(150245,1,true)'}
ORIGINAL_PARTNER_FORGE_BUNDLES={3332120: (3332036, 'AddGoods(3332036, 1*GetItemBatchUseCount(), 1)'), 3332122: (3332037, 'AddGoods(3332037, 1*GetItemBatchUseCount(), 1)'), 3332123: (3332038, 'AddGoods(3332038, 1*GetItemBatchUseCount(), 1)'), 3332124: (3332039, 'AddGoods(3332039, 1*GetItemBatchUseCount(), 1)'), 3332125: (3332040, 'AddGoods(3332040, 1*GetItemBatchUseCount(), 1)'), 3332126: (3332041, 'AddGoods(3332041, 1*GetItemBatchUseCount(), 1)'), 3332127: (3332042, 'AddGoods(3332042, 1*GetItemBatchUseCount(), 1)'), 3332128: (3332043, 'AddGoods(3332043, 1*GetItemBatchUseCount(), 1)'), 3332129: (3332044, 'AddGoods(3332044, 1*GetItemBatchUseCount(), 1)'), 3332130: (3332045, 'AddGoods(3332045, 1*GetItemBatchUseCount(), 1)'), 3332131: (3332046, 'AddGoods(3332046, 1*GetItemBatchUseCount(), 1)'), 3332132: (3332047, 'AddGoods(3332047, 1*GetItemBatchUseCount(), 1)'), 3332133: (3332048, 'AddGoods(3332048, 1*GetItemBatchUseCount(), 1)'), 3332134: (3332049, 'AddGoods(3332049, 1*GetItemBatchUseCount(), 1)'), 3332189: (3332169, 'AddGoods(3332169, 1*GetItemBatchUseCount(), 1)'), 3332191: (3332170, 'AddGoods(3332170, 1*GetItemBatchUseCount(), 1)'), 3332192: (3332171, 'AddGoods(3332171, 1*GetItemBatchUseCount(), 1)'), 3332193: (3332172, 'AddGoods(3332172, 1*GetItemBatchUseCount(), 1)'), 3332194: (3332173, 'AddGoods(3332173, 1*GetItemBatchUseCount(), 1)'), 3332195: (3332174, 'AddGoods(3332174, 1*GetItemBatchUseCount(), 1)'), 3332196: (3332175, 'AddGoods(3332175, 1*GetItemBatchUseCount(), 1)'), 3332197: (3332176, 'AddGoods(3332176, 1*GetItemBatchUseCount(), 1)'), 3332198: (3332177, 'AddGoods(3332177, 1*GetItemBatchUseCount(), 1)'), 3332199: (3332178, 'AddGoods(3332178, 1*GetItemBatchUseCount(), 1)'), 3332200: (3332179, 'AddGoods(3332179, 1*GetItemBatchUseCount(), 1)'), 3332201: (3332180, 'AddGoods(3332180, 1*GetItemBatchUseCount(), 1)'), 3332202: (3332181, 'AddGoods(3332181, 1*GetItemBatchUseCount(), 1)'), 3332203: (3332182, 'AddGoods(3332182, 1*GetItemBatchUseCount(), 1)')}
ORIGINAL_FIXED_BUNDLES=(
    '1001569',
    '2500007',
    '2500008',
    '2500018',
    '2500023',
    '2500042',
    '2500044',
    '2500046',
    '2500048',
    '2500050',
    '2500052',
    '2500054',
    '2500056',
    '2500058',
    '2500060',

    '3332120',
    '3332122',
    '3332123',
    '3332124',
    '3332125',
    '3332126',
    '3332127',
    '3332128',
    '3332129',
    '3332130',
    '3332131',
    '3332132',
    '3332133',
    '3332134',
    '3332189',
    '3332191',
    '3332192',
    '3332193',
    '3332194',
    '3332195',
    '3332196',
    '3332197',
    '3332198',
    '3332199',
    '3332200',
    '3332201',
    '3332202',
    '3332203',

    '1200031',
    '1200032',
    '3000207',
    '1001005',
    '1002201',
    '1002203',
    '1002204',
    '1002205',
    '1002206',
    '1002208',
    '1002210',
    '1002212',
    '1002215',
    '1002217',
    '1000993',
    '1000994',
    '1000995',
    '1000996',
    '1000997',
    '1001194',
    '1001195',
    '1001196',
    '1001197',
    '1001198',
    '1001285',
    '1001286',
    '1001287',
    '1001288',
    '1001289',
    '1001290',
    '1002119',
    '1002420',
    '1002517',
    '2400193',
    '2400197',
    '2400198',
    '2400199',
    '2400200',
    '2400201',
    '2400202',
    '2400210',
    '2400211',
    '2400212',
    '2400213',
    '2400214',
    '2400215',
    '2460012',
    '2460013',
    '2460014',
    '2460015',
    '2460016',
    '2460017',
    '2490716',
    '2490717',
    '2490718',
    '2490719',
    '2490720',
    '2490721',
    '2490860',
    '3000163',
    '3000164',
    '3000165',
    '3000166',
    '3000167',
    '3000168',
    '3000175',
    '3000209',
    '3000217',
    '3000218',
    '3000219',
    '3000220',
    '3000243',
    '3000244',
    '3000245',
    '3000246',
    '3000257',
    '3000258',
    '3000259',
    '3000260',
    '3000261',
    *ORIGINAL_TIMED_FIXED_BUNDLES,
    '1001221',
    '1001261',
    '1002164',
    '1801436',
    '2400143',
    '2400194',
    '2400195',
    '2490769',
    '2490812',
    '20271047',
    '1001370',
    '2490324',
    '2490700',
    '3000336',
    '3000337',
    '3000338',
    '3000339',
    '3000340',
    '20271055',
    '2490834',
    '1001280',
    '1001568',
    '2490233',
    '20251090',
    '40102026',
    '40102027',
    '40102028',
    '40102029',
    '40102030',
    '88603',
    '3000345',
    '3000346',
    '3000347',
    '3000348',
    '3000349',
    '3000350',
    '3000351',
    '3000352',
    '20251076',
    '20251086',
    '2491414',
    '17181','1001119','1002147','1002280','1002292','2490034','2490037','2490706',
    '2491008','2491021','2491062','20261031','20261032','20261050','20261051',
    '20261065','20261066','20261080','20261081','20271049','20271050','40103313',
    '1001051','1002165','1002170','1002178','40103073','40103074',
    '1000061','1000062','1000063','1000064','1000065','1000069',
    '1001034','1001035','1001036','1001057','1001058','1001125',
    '1001219','1001222','1001224','1001296','1001297','1001298',
    '1400048','1400049','1400051','1400052','1400054','1400055','1400056','1400057',
    '1400058','1400059','1400079','1400081','1400083','1400085','1400087','1400089',
    '1400091','1400093','1400095','1400096','1400097','1400099','1400100','1400101',
    '1400103','1400104','1400105','1400107','1400109','1400143','1400146','1400149',
    '1400152','1400153','1801543','2400141','2400205','2400206','2400207','2460219',
    '2490084','2490085','2490365','2490707','2491004','2491017','2491058',
    '40101601','40101602','40101603','40101604','40102024','40102025',
    '40102038','40102039','40102040','40102041','40102042','40102043','40102044',
    '40102045','40102046','40102047','40102048','40102049','40102050','40102051',
    '40103314','40103315','40103316','40103317','40103318','40103319','40103320',
    '1002145','3000342','20261028','20261029','20261042','20261045','20261047',
    '20261056','20261057','20261071','20261072','20261077','20261078',
    '1001120','1001121','1001122','1001123','1001160','1001447','1001448','1001449',
    '1400141','1400144','1400147','1400150','2400192',
    '1001836','2490259',
    '1001373','1002166','1084201','1084202','1084203','1084204',
    '1084205','1084303','1084306','1090232','20271052','20271053',
    '1001220','1001832','1001833','1001834','1001835','2400222',
    '1001223','3000378','40103323',
    '40101605','40101606','40101607','40101608',
    '40102031','40102032','40102033','40102034','40102035','40102036','40102037',
    '1400098','1400102','1400106','1400108',
    '1002143','1002144','2220408','2460220',
    '20261068','20261069','20261089','20261090',
    '1400142','1400145','1400148','1400151',
    '1000878','1000879','1000892','1001061',
    '20261040','20271064','20271065',
    '20261025','20261026','20261053','20261054','20261074','20261075',
    '20261034','20261035','20261059','20261060','20261083','20261084','2491562',
    '1002149','1002167','1801511','1801545',
    '20261037','20261038','20261062','20261063','20261086','20261087',
    '1002146','1002179',
    '1002278',
    '1002148',
    '1002168','20261048',
    '1001374','1001375','2490705',
    '1001706','40103331','40103332','20261094',
    '1001847','1801034','1801043','2490269','2490658','2490659','2491135','2491181',
    '2491407','2491408','2491409','3000353','20271056','20271057','20271058','20271059',
    '40103322','40103333','40103334',
    '1001118','1001376','1001408','1001409','1001415','1001837','1001838','1001839',
    '1001840','1001848','1801435','2400221','2490982','3000137','3000344',
    '1001542','1801180','2490193','3000177','3000247','3000248','3000249','3000250',
    '1001124','1001126','1001371','1001372','2400209','2490192','20271061',
    '1400080','1400082','1400084','1400086','1400088','1400090','1400092','1400094','2490323','1001012','1001026',
    '2490981','3000341',
    '1001130','1001131','1001132',
    '1001845','1801105','1801107','1801323','2490579','2490582','2490649','2490651','2490773','2490774','3000160','3000240',
    '2491385','2491386','2491387','2491388','2491389','2491390','2491391','2491392',
    '1400041','1400042','1400043','1400044','1400045','1400046','1400047','1400050','1400053',
    '1801106','2490580','2490581','2490650','2490775','3000161','3000162','3000241','3000242',
    '1001844','1001846','1801322','1801324',
    '1001841','1001842','1001843',
    '2490378',
    '2490632','2490911','3000396','3000502',
    '1002028','1002029','1002030',
    '2490645','2490679',
    '3000138',
    '1801519',
    '1001129',
    '1001801',
    '1001127','1001128',
    '20271062','20271063',
    '1801566',
    '1001166',
    '1001278',
)
ORIGINAL_EXTRA_FIXED_BUNDLES=(
    '1001010',
    '1001038',
    '1001039',
    '1001040',
    '1001136',
    '1001164',
    '1001165',
    '1001208',
    '1001262',
    '1001414',
    '1001418',
    '1001552',
    '1001570',
    '1001607',
    '1400024',
    '1400025',
    '1801044',
    '1801045',
    '1801068',
    '1801070',
    '1801078',
    '1801084',
    '1801092',
    '1801116',
    '1801182',
    '2400178',
    '2400186',
    '2400220',
    '2490112',
    '2490180',
    '2490184',
    '2490185',
    '2490282',
    '2490283',
    '2490321',
    '2490322',
    '2490549',
    '2490550',
    '2490621',
    '2490668',
    '2490725',
    '2490727',
    '20261092',
    '20261093',
    '20271048',
    '20271051',
    '20271060',
    '40103072',
    '40103302',
)
XIUWEI_LIMIT_SOURCE=ROOT/'static/welfare/5295b5be7fc2414b8e0291d9bfba2493_tabs_growth_resources.json'
XIUWEI_CALL=re.compile(r'\s*LuaAddActorXiuwei\(\s*([1-9]\d*)\s*(\*\s*GetItemBatchUseCount\(\))?\s*\)\s*;?\s*')
XIUWEI_CONDITION=re.compile(r'\s*if\s+LuaCanAddActorXiuwei\(\s*([1-9]\d*)\s*(\*\s*GetItemBatchUseCount\(\))?\s*\)\s*then\s+return\s+true\s+else\s+LuaSendNotice\("(?:空余|剩余)修为槽不足"\)\s*return\s+false\s+end\s*')
XIUWEI_REJECT_CONDITION=re.compile(r'\s*if\s+LuaCanAddActorXiuwei\(\s*([1-9]\d*)\s*(\*\s*GetItemBatchUseCount\(\))?\s*\)\s*~=\s*true\s+then\s+LuaSendNotice\("修为获得上限已满，无法阅读。"\)\s*;\s*return\s+false\s+else\s+return\s+true\s+end\s*')


@cache
def unbound_silver_limits():
    rows=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())['money_limits']
    caps=tuple(row['bag_max'] for row in rows)
    if [row['level'] for row in rows]!=list(range(1,201)) or any(type(cap)is not int or cap<=0 for cap in caps):
        raise ValueError('unsupported_original_unbound_silver_limits')
    return caps


def bound_silver_capacity(money_limits,required=0):
    levels=[r['level']for r in money_limits];caps={r['bag_max_bound']for r in money_limits}
    if levels!=list(range(1,201))or len(caps)!=1 or min(caps)<=0:raise ValueError('unsupported_original_bound_silver_limits')
    return dict(currency='bound_silver',required=required,maximum=next(iter(caps)),min_level=1,max_level=200)


def langwen_smelt_capacity(money_limits):
    # Original GetRemainScore23687DE uses MoneyLimitInfo+E8 minus the
    # type19 balance returned by2C54120 (money component+10+19*8).
    levels=[r['level']for r in money_limits]
    caps={struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),0xe8)[0]for r in money_limits}
    if levels!=list(range(1,201))or len(caps)!=1 or min(caps)<=0:raise ValueError('unsupported_original_langwen_smelt_limits')
    return dict(currency='langwen_smelt_points',required=0,maximum=next(iter(caps)),min_level=1,max_level=200)


def qingmei_capacity(money_limits):
    #6CD is zero-based; original nMoney_16_Max is the type15 cap at+C8.
    levels=[r['level']for r in money_limits]
    caps={struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),0xc8)[0]for r in money_limits}
    if levels!=list(range(1,201))or len(caps)!=1 or min(caps)<=0:raise ValueError('unsupported_original_qingmei_limits')
    return dict(currency='qingmei_tokens',required=0,maximum=next(iter(caps)),min_level=1,max_level=200)


def gift_money_capacity(money_limits,money_type,required=0):
    # MoneyLimitInfo names are one-based; the wallet slots in 6CD are zero-based.
    currency,offset=('native_money_11',0xa8)if money_type==11 else CAPPED_MONEY[money_type]
    caps={struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),offset)[0]for r in money_limits}
    if [r['level']for r in money_limits]!=list(range(1,201))or len(caps)!=1 or min(caps)<=0:
        raise ValueError('unsupported_original_gift_money_limits')
    return dict(currency=currency,required=required,maximum=next(iter(caps)),min_level=1,max_level=200)


def compile_simple(row,items,bindings,*,money_limits=None,additional_money_types=()):
    script=row['other_effect'];offset=0;goods=[];wallets=[];scales=set();binding_repair=False;binding_enum=False
    original=ORIGINAL_PARTNER_FORGE_BUNDLES.get(row['id'])
    if original is not None and script==original[1]:
        if bindings[row['id']]!=2:raise ValueError('Original partner gift must bind on acquisition')
        result=compile_simple(dict(row,other_effect=f'AddGoods({original[0]},1*GetItemBatchUseCount(),true)'),items,bindings,money_limits=money_limits,additional_money_types=additional_money_types)
        result.update(script=script,binding_token_normalization='numeric_1_to_true_for_original_bind_get_source')
        return result
    minimum=ORIGINAL_MIN_LEVEL_GIFTS.get(row['id'])
    if (minimum is not None and row['condition']==f'return CheckActorMinLevel({minimum})'
        and row['min_level']>=minimum):
        result=compile_simple(dict(row,condition=''),items,bindings,money_limits=money_limits,additional_money_types=additional_money_types)
        result['condition']=row['condition']
        return result
    definition=ORIGINAL_LEVEL_FIXED_BUNDLES.get(str(row['id']))
    if definition is not None and script==definition[0]:
        variants=[]
        for minimum,maximum,branch in definition[1]:
            rule=compile_simple(dict(row,other_effect=branch),items,bindings,money_limits=money_limits,additional_money_types=additional_money_types)
            rule['script']=script
            variants.append(dict(min_level=minimum,max_level=maximum,rule=rule))
        return dict(variants[-1]['rule'],level_variants=variants)
    condition=row['condition'];capacity=None;can_learn_spells=[]
    if condition:
        if (row['id'],condition,script,row['batch_max'])==(
                2020124,'return CanLearnSpell(20201443)',
                'AddGoods(2020125,1,true) AddGoods(8106665,1,true)',1):
            can_learn_spells=[20201443]
            condition=''
        else:
            check=re.fullmatch(r'\s*return\s+LuaCanAddActorMoney\(\s*(1|6|9)\s*,\s*([1-9]\d*)\s*\)\s*;?\s*',condition)
            notice=None
            if check is not None:
                money_type,required=map(int,check.groups())
            else:
                check=re.fullmatch(r'if LuaCanAddActorMoney\((1),([1-9]\d*),false\) then return true else LuaSendNotice\("([^"\\]+)"\) return false end',
                                   condition)
                if check is None:raise ValueError('unrecovered_reward_condition')
                money_type,required=map(int,check.groups()[:2])
                notice=check[3]
            if money_limits is None:raise ValueError('unrecovered_reward_condition')
            capacity=bound_silver_capacity(money_limits,required)if money_type==1 else gift_money_capacity(money_limits,money_type,required)
            if notice:capacity['notice']=notice
    while offset<len(script):
        match=CALL.match(script,offset)
        if match is None:raise ValueError('not_a_complete_fixed_reward_script')
        fn,tid,count,scale,bound=match.groups();tid=int(tid);count=int(count)
        if count<=0:raise ValueError('nonpositive_fixed_reward')
        if bound=='2':
            if fn!='AddGoods':raise ValueError('unrecovered_currency_binding_enum')
            # The existing third AddGoods argument controls binding. Numeric
            # BIND_GET=2 and a Lua truthy binding flag both require bound items.
            bound='true';binding_enum=True
        if bound=='ture':
            # These original bundle rows are BIND_GET sources. Correct their
            # misspelled true only where the existing source policy already
            # guarantees bound rewards; no unknown identifier is evaluated.
            if fn!='AddGoods'or bindings.get(row['id'])!=2:raise ValueError('unknown_binding_token')
            bound='true';binding_repair=True
        scales.add(bool(scale))
        if fn=='AddGoods':
            goods.append(f'AddGoods({tid},{count}'+(''if bound is None else ','+bound)+')')
        elif tid==5 and row['id']==DANGJIAN_GIFT:
            if (count!=100 or not scale or bound!='true' or money_limits is None
                or [r['level']for r in money_limits]!=list(range(1,201))
                or any(struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),0x78)[0] for r in money_limits)):
                raise ValueError('unrecovered_original_dangjian_rule')
            # Slot 5 is the tournament prediction currency (荡剑币). Its
            # original carrying-limit column is zero at every level.
            wallets.append(dict(currency='dangjian',count=count))
        elif tid==5 and row['id']==2490062:
            if (script!='LuaAddActorMoney(5,100);' or money_limits is None
                or [r['level']for r in money_limits]!=list(range(1,201))
                or any(struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),0x78)[0] for r in money_limits)):
                raise ValueError('unrecovered_original_dangjian_rule')
            wallets.append(dict(currency='dangjian',count=count))
        elif tid==5 and str(row['id'])in ORIGINAL_FIXED_BUNDLES and not scale and bound in(None,'true'):
            if (money_limits is None or [r['level']for r in money_limits]!=list(range(1,201))
                or any(struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),0x78)[0]for r in money_limits)):
                raise ValueError('unrecovered_original_dangjian_rule')
            wallets.append(dict(currency='dangjian',count=count))
        else:
            if (tid not in MONEY and tid not in (6,9,13)
                and not(tid==17 and str(row['id'])in ORIGINAL_FIXED_BUNDLES)
                and not(tid in(3,11,12,16,17,23,35)and tid in additional_money_types))or bound=='false':raise ValueError('unrecovered_currency_rule')
            if tid==3 and (money_limits is None or [r['level']for r in money_limits]!=list(range(1,201))
                    or any(struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),0x68)[0]for r in money_limits)):
                raise ValueError('original_store_score_limit_changed')
            currency='score'if tid==3 else'native_money_11'if tid==11 else MONEY[tid]if tid in MONEY else CAPPED_MONEY[tid][0]
            wallets.append(dict(currency=currency,count=count))
        offset=match.end()
    if not scales or len(scales)!=1:raise ValueError('mixed_or_empty_batch_semantics')
    # Reuse the original source restrictions and binding validation. The
    # placeholder validates a currency-only source and is never delivered.
    virtual=';'.join(goods)if goods else f'AddGoods({row["id"]},1,true)'
    result=compile_row(dict(row,other_effect=virtual,condition=''),items,bindings)
    if not goods:result['grants']=[]
    batch=next(iter(scales))
    if capacity and batch:raise ValueError('unrecovered_batch_money_condition')
    if capacity is None and any(g['currency']=='bound_silver'for g in wallets):
        if money_limits is None:raise ValueError('original_bound_silver_capacity_missing')
        capacity=bound_silver_capacity(money_limits)
    if batch and not 1<=row['batch_max']<=65535:raise ValueError('invalid_original_batch_limit')
    result.update(script=script,mode='native_simple_rewards',batch_max=row['batch_max']if batch else 1,
                  wallet_grants=wallets)
    if can_learn_spells:result.update(condition=row['condition'],can_learn_spells=can_learn_spells)
    if binding_repair:result['binding_token_repair']='ture_to_true_for_original_bind_get_source'
    if binding_enum:result['binding_token_normalization']='numeric_bind_get_2_to_true'
    if condition:result['condition']=condition
    if capacity:result['wallet_capacity_checks']=[capacity]
    for money_type,(currency,_) in CAPPED_MONEY.items():
        if any(g['currency']==currency for g in wallets)and not(capacity and capacity['currency']==currency):
            if money_limits is None:raise ValueError('original_gift_money_capacity_missing')
            result.setdefault('wallet_capacity_checks',[]).append(gift_money_capacity(money_limits,money_type))
    if any(g['currency']=='qingmei_tokens'for g in wallets):
        if money_limits is None:raise ValueError('original_qingmei_capacity_missing')
        result.setdefault('wallet_capacity_checks',[]).append(qingmei_capacity(money_limits))
    if any(g['currency']=='langwen_smelt_points'for g in wallets):
        if money_limits is None:raise ValueError('original_langwen_smelt_capacity_missing')
        result.setdefault('wallet_capacity_checks',[]).append(langwen_smelt_capacity(money_limits))
    if any(g['currency']=='native_money_11'for g in wallets):
        if money_limits is None:raise ValueError('original_gift_money_capacity_missing')
        result.setdefault('wallet_capacity_checks',[]).append(gift_money_capacity(money_limits,11))
    return result


def compile_xiuwei(row,items,bindings,limits):
    call=XIUWEI_CALL.fullmatch(row['other_effect'])
    if call is None:raise ValueError('not_a_complete_fixed_xiuwei_script')
    count=int(call[1]);batch=bool(call[2]);condition=row['condition']
    if condition:
        check=XIUWEI_CONDITION.fullmatch(condition)or XIUWEI_REJECT_CONDITION.fullmatch(condition)
        if check is None or int(check[1])!=count or bool(check[2])!=batch:
            raise ValueError('unrecovered_or_mismatched_xiuwei_condition')
    if row['extra_type']!=0:raise ValueError('additional_xiuwei_source_effect')
    if batch and not 1<=row['batch_max']<=65535:raise ValueError('invalid_original_xiuwei_batch_limit')
    caps={r['maximum']for r in limits}
    if [r['level']for r in limits]!=list(range(1,201))or len(caps)!=1 or min(caps)<=0:
        raise ValueError('unsupported_original_xiuwei_limits')
    result=compile_row(dict(row,other_effect=f'AddGoods({row["id"]},1,true)',condition=''),items,bindings)
    result.update(script=row['other_effect'],grants=[],mode='native_simple_rewards',batch_max=row['batch_max']if batch else 1,
        wallet_grants=[dict(currency='xiuwei',count=count)],
        wallet_capacity_checks=[dict(currency='xiuwei',required=0,maximum=next(iter(caps)),min_level=1,max_level=200)])
    if condition:result['condition']=condition
    return result


def compile_mixed_xiuwei(row,items,bindings,money_limits,limits):
    script=ORIGINAL_MIXED_XIUWEI_BUNDLES[row['id']]
    condition='if LuaCanAddActorXiuwei(1000000) then return true else LuaSendNotice("空余修为槽不足1000000。") return false end'
    if row['other_effect']!=script or row['condition']!=condition or row['batch_max']!=1:
        raise ValueError('Original mixed Xiuwei reward changed')
    call='LuaAddActorXiuwei(1000000);'
    fixed=compile_simple(dict(row,other_effect=script.replace(call,'',1),condition=''),items,bindings,money_limits=money_limits)
    growth=compile_xiuwei(dict(row,other_effect=call,condition=''),items,bindings,limits)
    fixed['wallet_grants'].extend(growth['wallet_grants'])
    growth['wallet_capacity_checks'][0]['notice']='空余修为槽不足1000000。'
    fixed.setdefault('wallet_capacity_checks',[]).extend(growth['wallet_capacity_checks'])
    fixed.update(script=script,condition=condition)
    return fixed


def compile_island_profit(row,items,bindings,money_limits):
    if row['id']==40103330:
        script='LuaAddActorMoney(11,14000*GetItemBatchUseCount(),true) AddActorGlobalIslandProfit(14000*GetItemBatchUseCount())'
        notice='本周宋钱利润不足无法使用。'
        condition=('if not LuaCanAddActorMoney(11,14000*GetItemBatchUseCount(),true) then LuaSendNotice("宋钱已达上限无法使用。") '
                   'elseif GetActorGlobalIslandMaxProfit()-GetActorGlobalIslandWeekProfit()<14000*GetItemBatchUseCount() then '
                   f'LuaSendNotice("{notice}") return false else return true end')
        if (row['other_effect'],row['condition'],row['min_level'],row['max_level'],row['batch_max'],row['cooldown'],row['extra_type'])!=(script,condition,1,0,9999,20,0):
            raise ValueError('Original 14000 island profit gift changed')
        rule=compile_row(dict(row,other_effect=f'AddGoods({row["id"]},1,true)',condition=''),items,bindings)
        rule.update(script=script,condition=condition,grants=[],mode='native_simple_rewards',batch_max=9999,
                    wallet_grants=[dict(currency='native_money_11',count=14000)],
                    wallet_capacity_checks=[gift_money_capacity(money_limits,11,14000)],
                    island_profit=14000,island_profit_notice=notice)
        return rule
    script='LuaAddActorMoney(11,10000,false) AddActorGlobalIslandProfit(10000)'
    condition=(f'if not LuaCanAddActorMoney(11,10000,false) then LuaSendNotice("{BALANCE_LIMIT_NOTICE}") return false '
               f'elseif GetActorGlobalIslandMaxProfit()-GetActorGlobalIslandWeekProfit()<10000 then '
               f'LuaSendNotice("{WEEKLY_LIMIT_NOTICE}") return false else return true end')
    if (row['other_effect'],row['condition'],row['min_level'],row['batch_max'],row['extra_type'])!=(script,condition,41,1,0):
        raise ValueError('Original island profit gift changed')
    rule=compile_row(dict(row,other_effect=f'AddGoods({row["id"]},1,true)',condition=''),items,bindings)
    rule.update(script=script,condition=condition,grants=[],mode='native_simple_rewards',batch_max=1,
        wallet_grants=[dict(currency='native_money_11',count=10000)],
        wallet_capacity_checks=[gift_money_capacity(money_limits,11,10000)],island_profit=10000)
    return rule


def compile_additional_money(row,items,bindings,money_limits):
    money_type,count,batch_max,script=ADDITIONAL_MONEY_GIFTS[row['id']]
    condition=''
    if row['id']==182446:
        condition=('if not LuaCanAddActorMoney(21,500*GetItemBatchUseCount(),false) then '
                   f'LuaSendNotice("{VILLA_SHELLS_LIMIT_NOTICE}") return false else return true end')
    elif row['id']==20160010:
        condition=('if not LuaCanAddActorMoney(9,20*GetItemBatchUseCount(),true) then '
                   f'LuaSendNotice("{TIANKUI_LIMIT_NOTICE}") return false else return true end')
    if (row['other_effect'],row['condition'],row['batch_max'],row['extra_type'])!=(script,condition,batch_max,0):
        raise ValueError('Original currency gift changed')
    rule=compile_row(dict(row,other_effect=f'AddGoods({row["id"]},1,true)',condition=''),items,bindings)
    capacity=gift_money_capacity(money_limits,money_type)
    if condition:
        capacity['notice']=TIANKUI_LIMIT_NOTICE if row['id']==20160010 else VILLA_SHELLS_LIMIT_NOTICE
    rule.update(script=script,condition=condition,grants=[],mode='native_simple_rewards',batch_max=batch_max,
                wallet_grants=[dict(currency=capacity['currency'],count=count)],wallet_capacity_checks=[capacity])
    return rule


def apply_simple_rules(doc):
    # Same complete original snapshot used by the fixed-box compiler.
    path=ROOT/'static/feature_resources/runtime_20261030_150404/items.jsonl'
    events=[json.loads(line)['payload']for line in path.read_text(encoding='utf8').splitlines()]
    done=[e for e in events if e.get('kind')=='gift_resource_done']
    if len(done)!=1 or done[0]['errors']:raise ValueError('Incomplete fixed reward source')
    bindings={r['id']:r['binding']for e in events if e.get('kind')=='gift_item_binding_rows'for r in e['rows']}
    rows={str(r['id']):r for e in events if e.get('kind')=='gift_item_rows'for r in e['rows']}
    if len(rows)!=done[0]['matched']or len(bindings)!=done[0]['count']:raise ValueError('Fixed reward source count mismatch')
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['schema']!='tianya-mall-original-resource-audit-v1'or not audit['read_only']:
        raise ValueError('Original item lifetime evidence missing')
    growth=json.loads(XIUWEI_LIMIT_SOURCE.read_bytes())
    if not growth['read_only']or not growth['capture_complete']:raise ValueError('Original Xiuwei limit evidence incomplete')
    voucher_soul=json.loads(VOUCHER_SOUL_SOURCE.read_bytes())
    voucher_policy=voucher_soul['item_policy']
    voucher_key=str(voucher_policy['id'])
    voucher_row=rows[voucher_key]
    if (voucher_key!='1801612' or voucher_row['other_effect']!=voucher_soul['script']
        or voucher_row['batch_max']!=voucher_soul['batch_max'] or voucher_row['condition']):
        raise ValueError('Original voucher soul reward changed')
    original_policies=json.loads((ROOT/'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    original_roots=(*MONEY_EXCHANGE_CERTIFICATES,*ORIGINAL_CURRENCY_ONLY_GIFTS,*ORIGINAL_FIXED_BUNDLES,
                    *ORIGINAL_EXTRA_FIXED_BUNDLES,'18020005')  # 退役道具系统补偿发放的5千修为丹。
    bundle_targets={match[2] for key in (*ORIGINAL_FIXED_BUNDLES,*ORIGINAL_EXTRA_FIXED_BUNDLES)
                    for match in CALL.finditer(rows[key]['other_effect']) if match[1]=='AddGoods'}
    bundle_targets.update(str(tid)for tid,_ in ORIGINAL_PARTNER_FORGE_BUNDLES.values())
    tingxia_items=('2020124','2020125','8106665')
    policies={**audit['item_policies'],**consumer_rewards()['extra_item_policies'],voucher_key:voucher_policy,
              **{key:original_policies[key] for key in (*original_roots,*tingxia_items,*bundle_targets)}}
    for key,policy in policies.items():
        tid=int(key)
        if tid in bindings and bindings[tid]!=policy['binding']:raise ValueError('Original reward binding snapshots disagree')
        bindings[tid]=policy['binding']
    lifetime=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')
    pending=reward_item_roots(ROOT/'static/mall')|{voucher_key,*original_roots,'2020124'};seen=set()
    while pending:
        key=pending.pop()
        if key in seen:continue
        seen.add(key);rule=doc['items'].get(key)
        if rule is None:
            row=rows.get(key)
            if row is None:continue
            missing_binding=doc['unsupported'].get(key,{}).get('reason')=='unknown_reward_binding'
            numeric_binding=re.search(r'AddGoods\(\s*\d+\s*,\s*\d+\s*,\s*2\s*\)',row['other_effect'])
            can_learn_condition=(row['id'],row['condition'],row['other_effect'],row['batch_max'])==(
                2020124,'return CanLearnSpell(20201443)',
                'AddGoods(2020125,1,true) AddGoods(8106665,1,true)',1)
            if key not in ORIGINAL_LEVEL_FIXED_BUNDLES and key not in ORIGINAL_TIMED_FIXED_BUNDLES and key not in ORIGINAL_EXTRA_FIXED_BUNDLES and not can_learn_condition and not missing_binding and not numeric_binding and 'ture'not in row['other_effect']and 'GetItemBatchUseCount()'not in row['other_effect']and 'LuaAddActorMoney'not in row['other_effect']and 'LuaAddActorXiuwei'not in row['other_effect']:continue
            try:
                if row['id'] in (ISLAND_PROFIT_GIFT,40103330):
                    rule=compile_island_profit(row,items,bindings,audit['money_limits'])
                elif row['id'] in ADDITIONAL_MONEY_GIFTS:
                    rule=compile_additional_money(row,items,bindings,audit['money_limits'])
                elif row['id']in ORIGINAL_MIXED_XIUWEI_BUNDLES:
                    rule=compile_mixed_xiuwei(row,items,bindings,audit['money_limits'],growth['tables']['xiuwei_limits'])
                elif 'LuaAddActorXiuwei'in row['other_effect']:
                    rule=compile_xiuwei(row,items,bindings,growth['tables']['xiuwei_limits'])
                else:
                    rule=compile_simple(row,items,bindings,money_limits=audit['money_limits'])
            except ValueError:continue  # Unsupported script stays in the audit list.
            checked=[key,*[str(g['template_id'])for g in rule['grants']]]
            if any(k not in policies for k in checked):continue
            timed=[k for k in checked if any(policies[k][f]for f in lifetime)]
            if timed:
                if key in ORIGINAL_TIMED_FIXED_BUNDLES:
                    from native_item_lifetime import rules as lifetime_rules
                    restored=lifetime_rules()
                    if any(policies[k]['count_limit_id'] or {f:policies[k][f]for f in lifetime[:-1]}!=restored.get(k) for k in timed):continue
                elif key in ORIGINAL_EXTRA_FIXED_BUNDLES:
                    from native_item_lifetime import currency_gift_lifetimes,rules as lifetime_rules
                    restored=lifetime_rules()|currency_gift_lifetimes()
                    if any(policies[k]['count_limit_id'] or {f:policies[k][f]for f in lifetime[:-1]}!=restored.get(k) for k in timed):continue
                else:
                    if key!='88605' or timed!=['88605']:continue
                    from native_item_lifetime import currency_gift_lifetimes
                    if (policies[key]['count_limit_id']
                        or {f:policies[key][f]for f in lifetime[:-1]}!=currency_gift_lifetimes()[key]):continue
            if policies[key]['binding']!=bindings[row['id']]:raise ValueError('Original fixed source binding changed')
            doc['items'][key]=rule;doc['unsupported'].pop(key,None)
        # These fixed bundles reuse independently registered or system consumers; retain
        # each child's existing compiler and rule mode.
        if key not in ORIGINAL_FIXED_BUNDLES:
            pending.update(str(g['template_id'])for g in reward_grants(rule))


_CONDITIONAL_XIUWEI_PATTERNS = (
    re.compile(r'^\s*if\s+CheckActorMinLevel\(GetServerLevel\(\)-5\)\s+then\s+return\s+LuaAddActorXiuwei\((\d+)(\*GetItemBatchUseCount\(\))?\)\s+else\s+return\s+LuaAddActorExp\(\1\2\)\s+end\s*$'),
    re.compile(r'^\s*if\s+CheckActorMaxLevel\(\d+\)\s+and\s+LuaCanAddActorExp\((\d+)\)\s+then\s+return\s+LuaAddActorExp\(\1\)\s+elseif\s+LuaCanAddActorXiuwei\(\1\)\s+then\s+return\s+LuaAddActorXiuwei\(\1\)\s+end\s*$'),
)


def apply_conditional_xiuwei_rules(doc):
    """Support Exp-or-Xiuwei conditional potions (e.g. 沐雨·天降 150022, 沐雨·新晴 150001..150025)."""
    rows = json.loads((ROOT / 'static/gifts/item_gift_rows.json').read_bytes())['items']
    items = json.loads((ROOT / 'static/mall/item_catalog.json').read_bytes())['items']
    policies = json.loads((ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json').read_bytes())
    growth = json.loads(XIUWEI_LIMIT_SOURCE.read_bytes())['tables']['xiuwei_limits']
    caps = {r['maximum'] for r in growth}
    if [r['level'] for r in growth] != list(range(1, 201)) or len(caps) != 1 or min(caps) <= 0:
        raise ValueError('unsupported_original_xiuwei_limits')
    maximum = next(iter(caps))
    for key, row in rows.items():
        if key in doc['items']:
            continue
        eff = row.get('other_effect') or ''
        match = None
        for pat in _CONDITIONAL_XIUWEI_PATTERNS:
            match = pat.fullmatch(eff)
            if match is not None:
                break
        if match is None:
            continue
        if key not in items or key not in policies:
            continue
        count = int(match.group(1))
        batch = bool(match.lastindex and match.lastindex >= 2 and match.group(2))
        bindings = {row['id']: policies[key]['binding']}
        rule = compile_row(dict(row, other_effect=f'AddGoods({row["id"]},1,true)', condition=''), items, bindings)
        rule.update(
            script=eff,
            grants=[],
            mode='native_simple_rewards',
            batch_max=row['batch_max'] if batch else 1,
            wallet_grants=[dict(currency='xiuwei', count=count)],
            wallet_capacity_checks=[dict(currency='xiuwei', required=0, maximum=maximum, min_level=1, max_level=200)],
        )
        if row.get('condition'):
            rule['condition'] = row['condition']
        doc['items'][key] = rule
        doc['unsupported'].pop(key, None)
