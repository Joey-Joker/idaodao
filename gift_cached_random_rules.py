"""完整普通LuaActorUseRandomBox脚本及已读回的分组奖励。"""
import hashlib,json,math,re,struct
from pathlib import Path
from gift_catalog import compile_row,reward_grants
from gift_simple_rules import CALL,MONEY,bound_silver_capacity,langwen_smelt_capacity,qingmei_capacity,gift_money_capacity
from gift_reward_roots import reward_item_roots
from gift_decoded_cached_rules import (SHENJIAN_ITEM,SHENJIAN_POOL,load_shenjian_pool,
    FIRST_PURCHASE_ITEM,FIRST_PURCHASE_POOL,load_first_purchase_pool,
    load_pools as load_decoded_pools,compile_pool as compile_decoded_pool)

ROOT=Path(__file__).resolve().parent
RANDOM=re.compile(r'\s*LuaActorUseRandomBox\(\s*(\d+)\s*\)\s*;?\s*')
LIFETIME=('expire_type','expire_duration','expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes','count_limit_id')

ORIGINAL_FAMILY_REWARD_BOXES = {
    1001615: (1050, 'd1c905b80572dfaba7c4a91ca5d3578eb544fcfd7afd0eeadee344f7c2a62a84'),
    1001617: (990, '303805d9179f10135b41e40d2a7423bace54535c4cd00ac1c710b9ad5a764ae3'),
    1001618: (960, '480dfa192a419f01594e1aba1ef2474d2f2bbf60b44afd119ab372e20933dfc7'),
    1001619: (930, 'f8f541a77210af7c901a93dbc10a2a8301756f045140b41206fde4ee55eb6f26'),
    1001620: (900, '359d9cf22f3afb3f5b86a5b88d4d63d298a3765851e606536e4c1802b343e51d'),
    1001621: (870, 'c3875be358c2a8d9e5ea6fc6340592119a5dcfad901f78d8b2a504b58184eb1f'),
    1001622: (810, '5a7ef79c16247de47a49c2660356a041310d9a69f58d84c000cbe5de19c1a9a7'),
    1001623: (750, '4e1833282cde339d0fb235eeb212e8894070014de7a78a857b9fffc8eec50f43'),
    1001624: (690, '6eda9997b094f4a8fe73863f47e1c728b5bf51e305bec413e87bbbfbbfa78c03'),
    1001625: (630, 'e320e4a68ee64d9b0dd3863331f89c93e8ff606734bfa185c2e42583871ed40a'),
    1001626: (570, 'bc588ab45ff417ada4872acea3c9846b2ee43484139b730c400f4af72b57219d'),
    1001627: (510, 'a3aea046efcbef609afc4b8c5992ee3adc211311998b4205a2a07fe3b9f23085'),
    1001338: (700, 'edaf4bf9f4069dc12ee80321b3fa257f58b623994bcd7f9e092068e2bfa0e4af'),
    1001339: (680, '99ab1d33c48722c65a89fe4f3c8e9baf3aa2c0057c75df3ca134251ed4367ad6'),
    1001340: (660, '2b73d3af44e1f8c8d5a17ebc81f8475b39379500a0543e75c74d12f1d98fa670'),
    1001341: (640, 'c29a3244e0b282e7e5a12e46d6c47eaa5d09b563ba295db38914d9921265339e'),
    1001342: (620, '05dc9033c8ec81b5e17df13cc989419c9879a361e0fba9806ce1da57206a135e'),
    1001343: (600, 'b31fc3592fe629dee45c70c735f21b1ee8704e5cac6d0850f9c658fa69940d63'),
    1001344: (580, '3c66d1fbcb6a53605b45d3891508da752dd37cb7513372c18bef51d71dbbdfd8'),
    1001345: (540, '90c802c694b6218447f2d82385e2e842524b738425303f7a8f9558266d537744'),
    1001346: (500, 'b403b48844957ee9f154744fa937bbc046b8105e2657f9231a86034401e7c158'),
    1001347: (460, '0529477ae926f81a428fe7827059e72672dcc8b4100061bfc32394b7209ac53e'),
    1001348: (420, 'e61841166ce9a4714fb7f0d759b5847087ca3696f8bb0b8d89f7ab719e9f682d'),
    1001349: (380, '1a87d828a867091a791c2582adf1742b79f96623b5b876e73b54e518d0629661'),
    1001350: (340, 'f58b7be11b1729fe4b6ed18a25f3da85c8fb326e45ae3b9cea45ad7537b9f662'),
    1001386: (1050, '93658cc7ef61415517cddb53577f4898b83bef0602c6c2b325fd3a349cfe1b64'),
    1001388: (990, '5c6c010f6d94364df4c6cac6fee9fb11570e64ee6c065be61e874acd3deebea6'),
    1001389: (960, '7b1470c647b78d2c90340b83eb44bc50a536f7dc9cfc241666968feda7f9b2e4'),
    1001390: (930, '51afdd55d06d487d991d6ef81473545cfd99d2fce0aee4c7fca40d8febc6b1c7'),
    1001391: (900, '131621830f88f01f50453d54ee2feaf64b50fbfc5a121b8ddc8d56a049d556d7'),
    1001392: (870, 'ab8a783b365719a3be9eba3da2a21ac2670fc120a21aecaf28c8f52433673065'),
    1001393: (810, '5049a13d2e484c323ce4f5cf95930689196e42035b1c3541a95bd3a97de75b5a'),
    1001394: (750, 'b2a5c3d4f1a13c24e13516fb7444303b3b016c115d185526e7f847bea9a0c2ce'),
    1001395: (690, 'c8efc6f974130d38200e0348827b7ab35b7c229de0a82099457cbac672f04595'),
    1001396: (630, '78ec8aa387a4bd6dd887362c4a8eaa1ab2e4120a73aebeeea7d38e1ad3db4885'),
    1001397: (570, '1206917dcb39afd6b89235db92bf555d373b6fe21b6dc1efafbeaa38c6642141'),
    1001398: (510, 'fcb9f238a1684e57836467d64eeeee47a9ef0fa7e8da315573b8e145b7b91807'),
    1001420: (1050, 'b7df005c867965288ec9c348a22537a853f15544fb2fe211f390dbb86a77ca6a'),
    1001422: (990, '248900cf897cd4eefc521f86f89afa80099ae7512914202c90b2361d58a2f8eb'),
    1001423: (960, 'bff8d1a3a35a0fd246d801666ae30bdf8d9f20fe42639663ad675e3cc452160e'),
    1001424: (930, '7e8f513b7a90414d80bd6eb245929cb7a31cb35094d9e2564e3383f4a8d19731'),
    1001425: (900, '5d6251528a285e7e63c761fe07f4e330a6b18e246bc94e75cebef6969dc9c0c2'),
    1001426: (870, '109f1d90c506a74875a768367b6d85b921f0690d871b39e8972a902446322212'),
    1001427: (810, 'b855f51ec63b10364971dce010f554db3eefb00553379cde9463c072bbceda4f'),
    1001428: (750, '3dd4d46cf51f4223a1c2098e39d9b2e6d4f892119df62942b515318622cb3a21'),
    1001429: (690, '16a46a0a983c35c14042479031c431372477c1efe3ca18c271a9923eeafa10d8'),
    1001430: (630, 'aa0573606c40683d18cdd8b420ec7327db998d4de255af0ea6e45026eee44682'),
    1001431: (570, '44d3eaf75cdb65b73bf4221841c985c2198b94fd2f7fa5868e9b7d31153d182d'),
    1001432: (510, '295a4bad2c2874d5859b91672956e51842101624031bd0ca4d9ddc1abf0ea292'),
    1001434: (1050, 'b7df005c867965288ec9c348a22537a853f15544fb2fe211f390dbb86a77ca6a'),
    1001436: (990, 'e8d3adabf8ff4df052f65934ce8cd7d2f9d56f7ca2487e7a920c98fc1f8acccf'),
    1001437: (960, '073ad0c291b0cde856a5770eb8c323b7347ca8c580171ff5eeb3f64042446515'),
    1001438: (930, '5eb336963fd8a2044d743411390b3dc1e08f37d80e2500a57f01cbc686170357'),
    1001439: (900, '3f28606ae487a9040e7d02de7e4e42c869a83df6be7583f30ee1ef1d4f1b1b4f'),
    1001440: (870, '3ac686079395ca032c4f0a1ad9bc24dd7fbaf02ecc9ae2f10c6464e36d3b3ec8'),
    1001441: (810, '89b9fd3717c9e748162b2be3453f97ac48e4af93ac21a7aa3a8ddefc32e7c18c'),
    1001442: (750, '4330441b7b7b39403853c9cd8c831254abcbb216a92a4d3e58e0712750fd0036'),
    1001443: (690, 'caabff4ffbfda4314a6af62ea3825e262e66583518801d3a3009790e2873d489'),
    1001444: (630, '4906a29ecaa0949278854a53fcd50d20bdd0c8729972790585a21eb43a39f422'),
    1001445: (570, '3414dbb5d8238b67fb4e1289edcb59b277ef1dc78b376fb7a7f4dd41eac88b36'),
    1001446: (510, 'e2f341afc5048e4dbea3cef0f3a5ea96d4456ce8cc32430c426237316898bdea'),
    1001575: (1050, '058da7d3dc27ed4551bfb5d85c27a52b31f4b22a1d2f78e8a0e8b79209b6254b'),
    1001577: (990, '0e43730deb42037522350de8288283cb8196d8cdbfe62d8191ffbeb2636b914a'),
    1001578: (960, '5365d56fcdb02721c0d2d4d900e228f7ad4864d7da793b1dd3fe7c5dd622f2ea'),
    1001579: (930, '60df3053fc3818a62aa169a49d2ca50d7339c00042b8ec55535e1eba3d6f6a0c'),
    1001580: (900, 'e88e27b895b9df5a71ea4974ce3f88c4ff2a0568714352ba6f6c748d8ff92dcb'),
    1001581: (870, '32e6a129ecea8e6e236678fe2c77945940e928c2752c811e2b58c226e9803c42'),
    1001582: (810, '1d752134853207654942443b068da1af35f1cbcdb9fce05a6aca1438426e7ec8'),
    1001583: (750, 'c8e16bfca395bdc00c7c58580f2d0760168e2a728240c6f5bd785da9caeb5976'),
    1001584: (690, '135329f05f61904f2824cd45cbe207f3ffa64552d54e803e932b169446d6237e'),
    1001585: (630, '968ff6f175dd070aa3bdb7f377126b678555c95acbbfa9bec38e3d8afec2c8d4'),
    1001586: (570, '17c66acdba336a679d9aed4ae92700a3d9ba309723419bbb431dfd98686603b0'),
    1001587: (510, '4b6957b22918331bbdb398929cdcea0d8c12ae90a2b47ecb7b044831cb9cc8a0'),
    1001590: (1050, '058da7d3dc27ed4551bfb5d85c27a52b31f4b22a1d2f78e8a0e8b79209b6254b'),
    1001592: (990, '0e43730deb42037522350de8288283cb8196d8cdbfe62d8191ffbeb2636b914a'),
    1001593: (960, '5365d56fcdb02721c0d2d4d900e228f7ad4864d7da793b1dd3fe7c5dd622f2ea'),
    1001594: (930, '60df3053fc3818a62aa169a49d2ca50d7339c00042b8ec55535e1eba3d6f6a0c'),
    1001595: (900, 'e88e27b895b9df5a71ea4974ce3f88c4ff2a0568714352ba6f6c748d8ff92dcb'),
    1001596: (870, '32e6a129ecea8e6e236678fe2c77945940e928c2752c811e2b58c226e9803c42'),
    1001597: (810, '1d752134853207654942443b068da1af35f1cbcdb9fce05a6aca1438426e7ec8'),
    1001598: (750, 'c8e16bfca395bdc00c7c58580f2d0760168e2a728240c6f5bd785da9caeb5976'),
    1001599: (690, '135329f05f61904f2824cd45cbe207f3ffa64552d54e803e932b169446d6237e'),
    1001600: (630, '968ff6f175dd070aa3bdb7f377126b678555c95acbbfa9bec38e3d8afec2c8d4'),
    1001601: (570, '17c66acdba336a679d9aed4ae92700a3d9ba309723419bbb431dfd98686603b0'),
    1001602: (510, '4b6957b22918331bbdb398929cdcea0d8c12ae90a2b47ecb7b044831cb9cc8a0'),
}
FAMILY_REWARD_CALL=re.compile(r'LuaAddFamilyContWithoutSum\(\d+\)\s*;?')

# The original item descriptions specify binding for each reward. The point
# and bound-point editions are distinct templates, independent of stack flags.
DYE_BOX_REWARDS = {
    1001548: (9966, {2490091: True, 2490092: True, 3000173: False, 1801101: True}),
    2490151: (9800, {2490091: True, 2490092: True, 2490152: False, 2490153: False}),
    1001877: (30310, {2490091: True, 2490092: True, 2490991: True, 2490992: True, 2490908: True}),
}
HOME_MATERIAL_BOX_REWARDS = {
    2490610: (9908, dict.fromkeys((550011, 550001, 2490047, 570002, 2490045, 2490046), False)),
    2490611: (9909, dict.fromkeys((550012, 550002, 2490047, 570002), False)),
}
WELCOME_RELIEF_BOX = 2490057
WELCOME_RELIEF_POOL = 9706
WELCOME_RELIEF_LIMITS = {9554047: 6, 9554049: 7, 9554048: 8}
FIRST_PURCHASE_POLICY_SOURCE = ROOT/'static/mall/general_item_resources_20261112/normal_item_policy_rows.json'
FIRST_PURCHASE_POLICY_SHA256 = '9746cced4056874bf642e378a6d5e40544136a914b922ea6335bde55bdce7bd0'
BIANSHI_REWARDS = (110103, 110602, 110203, 110702, 110303, 110802, 110403, 110902,
                   110503, 120602, 110601, 120702, 120703, 110701, 120803, 120802,
                   110801, 120903, 120902, 110901, 121002, 121003, 120103, 130602,
                   120203, 130702, 120303, 130802, 120403, 130902, 120503, 131002,
                   131102, 120601, 131202, 120701, 120801, 120901, 121001, 130103,
                   130203, 130303, 130403, 130503, 130601, 130701, 130801, 130901,
                   131001, 131101, 131201, 140102)
BIANSHI_UNBOUND_REWARDS = (120703, 120803, 120903, 121003)
UNBOUND_ROUND_BOX_REWARDS = {1001054: 130803, 1001055: 130903}
CLIENT_BOXES = {1000724: (9517, 200, (1,) * 31),
                1000725: (9518, 200, (1,) * 16),
                2490098: (9782, 50, (81, 200, 44, 60, 10, 5)),
                1801200: (9980, 0, (1,) * 3),
                1001234: (30074, 200, (1,) * 15),
                2490380: (9883, 200, (450,) * 15 + (100,) * 6 + (25,) * 6 + (10,) * 3),
                2490554: (9900, 200, (450,) * 15 + (160,) * 6 + (85,) * 6 + (73,) * 3),
                2490592: (9906, 200, (263,) * 15 + (160,) * 6 + (85,) * 6 + (73,) * 3),
                2490615: (9912, 200, (263,) * 15 + (145,) * 6 + (80,) * 6 + (57,) * 6),
                2490712: (9925, 200, (263,) * 15 + (145,) * 6 + (80,) * 6 + (57,) * 9),
                2490868: (9963, 200, (13,) * 15 + (10,) * 15 + (5,) * 6),
                2490871: (9968, 200, (35,) * 15 + (12,) * 3 + (8,) * 3),
                1001450: (9951, 200, (2,) * 3),
                2490509: (9894, 200, (2,) * 3),
                2490395: (9886, 200, (100,) * 6 + (25,) * 6 + (10,) * 3),
                2490560: (9901, 200, (160,) * 6 + (85,) * 6 + (73,) * 3),
                2490396: (9887, 200, (450,) * 15),
                2490561: (9902, 200, (450,) * 15),
                88302: (217, 0, (1,) * 3),
                1801057: (9953, 200, (1,) * 3),
                1801058: (9954, 200, (1,) * 3),
                2460008: (9952, 200, (10,) * 3),
                2490542: (9895, 200, (10,) * 3),
                2490667: (9919, 200, (100,) * 12 + (50,) * 3 + (25,) * 3),
                2490757: (9894, 200, (2,) * 3),
                1001049: (9722, 200, (39, 100, 39, 100, 39, 100, 39, 100,
                                     39, 100, 39, 100, 1, 39, 1, 100,
                                     39, 1, 100, 39, 100, 1, 39, 100,
                                     39, 100, 39, 100, 39, 100, 39, 100,
                                     100, 39, 100, 39, 39, 39, 39, 39,
                                     39, 39, 39, 39, 39, 39, 39, 39,
                                     39, 39, 39, 1200)),
                1001050: (9723, 200, (26, 125, 26, 125, 26, 125, 26, 125,
                                     26, 125, 26, 125, 1, 26, 1, 125,
                                     26, 1, 125, 26, 125, 1, 26, 125,
                                     26, 125, 26, 125, 26, 125, 26, 125,
                                     125, 26, 125, 26, 26, 26, 26, 26,
                                     26, 26, 26, 26, 26, 26, 26, 26,
                                     26, 26, 64, 1200)),
                1000723: (9516, 200, (1,) * 15),
                1000812: (9342, 200, (1,) * 16),
                1801033: (9950, 0, (1, 1)),
                1002154: (10204, 200, (42, 8, 42, 8)),
                1001054: (9767, 200, (1,)),
                1001055: (9768, 200, (1,)),
                2220162: (30256, 200, (1,) * 6),
                2220163: (30255, 200, (1,) * 3),
                2490733: (9928, 200, (682, 800, 300, 300, 200, 200) + (350, 900) * 4 + (3,) * 5)}
CLIENT_CLOSED_BOX_BATCH = {
    1000505: ((9113,), 'f8ff547fc1c530af9ff2381bcb9dcabd020fa9a13fd593b9e2a3584339438610'),
    1000518: ((9126,), '4eb2a530fc9a48b84b8752cb19b51aeed25e9166333f1bcbb9f00332caef3e3f'),
    1000519: ((9127,), 'e78696f1d542ce27e8f18f5d32f7370e458d95870504e94a0b4ecee38b35087f'),
    1000520: ((9128,), '26f05f39bdd5094f48294b800348ff7a1155196cadc6e0de9910caae135619d1'),
    1000526: ((9134,), 'fd8641096e40a67e41d34f215d31b2116b0f8268bfeef369fb70495fa5a7d9f7'),
    1000527: ((9135,), '9d46932e91493fe1c6dd72d4504fd99a529ddfeebc3afc20621f34a287a86474'),
    1000528: ((9136,), '48a40383678a961179fe4d05e1d0473473e02516ae0e52177f01f67d64e52446'),
    1000534: ((9142,), '07d2882cf6f099e65556ac1b91c8ea011d38bece6f678ad5f1efd983497faf58'),
    1000535: ((9143,), 'd770b1ba23dac299cd0a24a1dab08196ed680eccdad0817b7ddad4e460fae56d'),
    1000536: ((9144,), '71126194d53975587a7614f5741fd80a19f40136d0a083136b2c98b1f66a7db2'),
    1000572: ((9101,), '52438023705d191844daf0665f83bcb013ec3b583e9cad0abf273ed7a2e23f25'),
    1000573: ((9102,), 'e0787149534daeccbddf70eae1d251b4b449a5d1d83ae7857bc00b9a102836e2'),
    1000574: ((9103,), '5a3431ffe231f8b1a1809f048ae8fc8cca8f6726247ff0cd22217d0e4e42bf11'),
    1000635: ((9217,), 'd7645eaccb89955d39ab7630eb49830ef5e71e7095f7b00fc9b483a14dc630ee'),
    1000647: ((9226,), '598c7058970638a453a0f28f81ee3c1491064e9db73379f5cc642e11cc89089a'),
    1000681: ((9422,), 'c8a39bb4a07f227a817995e118bafbebd5891e5b7c9a855a72112c95019b4303'),
    1000682: ((9423,), '1bea0ac634ac78dd07899b527860616abbf54326187455b2ac2a7f0c484f8436'),
    1000708: ((9508,), 'bc612e05d233b391ed9eed3595bff8a0e749b4bc4f4f1399ce27f3b46885cf6c'),
    1000709: ((9509,), '3be9ea5f62ce250949e57800dddd3f12f6832b4d45fc885fb3e020ec8487a26c'),
    1000826: ((9594,), 'bf6eed644cd9ab64bf11caaed47752ffb4cd992a35dc4774a34b30e1d410d05a'),
    1000827: ((9595,), 'c3ed9c43523169727ecae1d6f9deb2a68a7eab7d864541b890b7f2615bb26af4'),
    1000828: ((9596,), 'ba4b9d18a3a9342b6604bc52ab4b0fbdeb07b18db4da04d6d18af05d2499bbe0'),
    1000858: ((9609,), 'cbe8aee07b8be7aed8a6f9a2d93f15d98e39cd2a7dbaae6ba220ac7205ed96f9'),
    1000888: ((9594,), '07814bd188af1de32dc41a1c2f4aa3544987e51ae160367837a905a21aa096fe'),
    1000889: ((9595,), '244fd3fcdab08f890d9d84365c7c696556fe48c7507ce2ed3d547a6b67baec0c'),
    1000890: ((9596,), '9b35c75d7a9cc908dfe0d71af03eacc743701ef7fe8ff53ec22c07908a4efadf'),
    1001063: ((9771,), '6e7e97d245ece637d26d69a272a109d882f16f2d1811331ae65df4692ac158b8'),
    1001903: ((6918,), '36d66d9e8e75463ee60020056f6dd5527c6ff607790237b1535c2bdb68b06698'),
    1400034: ((9650,), '67c4d072c1eefaa48ad2f09cb2c948198503b514126dda4a486a8728cb11a761'),
    1400035: ((9651,), '4bedd166977a239304c6adfa9fbdc5cc3f41b1b0c5147c1885636a2aad0f20dc'),
    1400036: ((9652,), '054bdda304fb3baad557cae20a8e1a1b8929b355b151c0f3e8a10372b40afe83'),
    1410002: ((26000, 26002), 'dcd95d222ba04c6dbfb2f018cfa91a6d25b67e355a13e34016edbf9dc4e4167c'),
    2002035: ((4020,), 'c2d968ed0b148a24ea827a02ad25cc3c3911a6beebd4b33179883ebe4b52da38'),
    2002065: ((9872,), '9a38640db541461910aaf982adde596bbe1acbfa453e5f983d9ea175d5b14f54'),
    2220181: ((30258,), '4581ea6f123cdb7d722a8ca3556bb3064cfec2954e1a5a03bd9b035ed5459814'),
    2430060: ((24014,), '74947eac1c5d75257cd75f917052a7a48e8736567342d464ff0a13888aede4b5'),
    2490058: ((9707,), '223533ba00023656537ef148948c45fdf2b0646741a2af6052cdce8513a7106b'),
    2490060: ((9710,), '7516a70ce1f4a3a9d8b4db3b599848e418c9f1a29aecc5a34324c1b05da1fb47'),
    2490186: ((9817, 9817), 'f8357ae4405524537c5ead8b5fe2f3f579dcb88c5f2ade4db0ed16489c7c0aa9'),
    2490842: ((9945,), '0cea7f69765d1b883102d4ebacecf79d7201ecb702dcf17281954cc0c2580171'),
    40103090: ((28029,), 'b28f009ca330f027a7732393e684bb7ed8869bec8477b15d95cd1447510f6713'),
}
ORIGINAL_CONDITIONAL_REWARD_BOXES = {
    1801030: (9905, 2500000, 'LuaAddActorMoney(1,2500000); LuaActorUseRandomBox(9905)'),
    1801080: (9936, 1200000, 'LuaAddActorMoney(1,1200000); LuaAddActorMoney(13,20); AddGoods(10701025,30,true);LuaActorUseRandomBox(9936)'),
    1801081: (9905, 3000000, 'LuaAddActorMoney(1,3000000); LuaActorUseRandomBox(9905)'),
    1801120: (9936, 1200000, 'LuaAddActorMoney(1,1500000); LuaAddActorMoney(13,25); AddGoods(10701026,30,true);LuaActorUseRandomBox(9936)'),
    1801121: (9905, 3000000, 'LuaAddActorMoney(1,3000000); LuaActorUseRandomBox(9905)'),
    2490586: (9905, 2500000, 'LuaAddActorMoney(1,2500000); LuaActorUseRandomBox(9905)'),
    2490664: (9905, 2500000, 'LuaAddActorMoney(1,2500000); LuaActorUseRandomBox(9905)'),
    2490771: (9936, 1000000, 'LuaAddActorMoney(1,1000000); AddGoods(10701024,20,true);AddGoods(1083002,1,true);LuaActorUseRandomBox(9936)'),
    2490891: (9936, 3000000, 'LuaAddActorMoney(1,3000000); LuaActorUseRandomBox(9936);'),
    2490937: (9905, 3000000, 'LuaAddActorMoney(1,3000000); LuaActorUseRandomBox(9905)'),
}
ORIGINAL_MIXED_REWARD_BOXES = {
    2490191: (9819, 'LuaAddActorMoney(1,450000);AddGoods(2490192,1,true);AddGoods(150019,35,true);AddGoods(10701018,40,true);LuaActorUseRandomBox(9819);LuaActorUseRandomBox(9819);LuaActorUseRandomBox(9819);AddGoods(2002023,10,true);'),
    2490189: (9818, 'LuaAddActorMoney(1,350000);AddGoods(2490190,1,true);AddGoods(150019,25,true);AddGoods(10701018,20,true);LuaActorUseRandomBox(9818);LuaActorUseRandomBox(9818);LuaActorUseRandomBox(9818);LuaActorUseRandomBox(9818);AddGoods(2002022,10,true);'),
    2490188: (9818, 'LuaAddActorMoney(1,300000);AddGoods(2490189,1,true);AddGoods(150019,20,true);AddGoods(10701017,40,true);LuaActorUseRandomBox(9818);LuaActorUseRandomBox(9818);AddGoods(2002019,10,true);'),
    2490187: (9817, 'LuaAddActorMoney(1,250000);AddGoods(2490188,1,true);AddGoods(150019,15,true);AddGoods(10701017,30,true);LuaActorUseRandomBox(9817);LuaActorUseRandomBox(9817);LuaActorUseRandomBox(9817);LuaActorUseRandomBox(9817);AddGoods(9002039,5,true);AddGoods(9002042,5,true);'),

    1001182: (9798, 'AddGoods(4013107,1,true);AddGoods(9554002,1,true);AddGoods(150020,3,true);LuaActorUseRandomBox(9798);AddGoods(6041015,1,true);AddGoods(6042015,1,true);AddGoods(6043015,1,true);AddGoods(6044015,1,true);LuaAddActorMoney(1,500000);'),
    1001167: (9789, 'LuaAddActorMoney(1,200000);AddGoods(9554006,3,true);LuaActorUseRandomBox(9789)'),
    1001176: (9798, 'AddGoods(4013107,1,true);AddGoods(9554002,1,true);AddGoods(150020,3,true);LuaActorUseRandomBox(9798);AddGoods(6003981,1,true);AddGoods(6004981,1,true);AddGoods(6005981,1,true);AddGoods(6008981,1,true);LuaAddActorMoney(1,500000);'),
    1001177: (9799, 'AddGoods(4013107,1,true);AddGoods(9554002,1,true);AddGoods(150020,3,true);LuaActorUseRandomBox(9799);AddGoods(6000041,1,true);AddGoods(6000042,1,true);AddGoods(6000043,1,true);AddGoods(6000044,1,true);LuaAddActorMoney(1,500000);'),
    1001178: (9798, 'AddGoods(4013107,1,true);AddGoods(9554002,1,true);AddGoods(150020,3,true);LuaActorUseRandomBox(9798);AddGoods(6000013,1,true);AddGoods(6000014,1,true);AddGoods(6000015,1,true);AddGoods(6000016,1,true);LuaAddActorMoney(1,500000);'),
    1001179: (9799, 'AddGoods(4013107,1,true);AddGoods(9554002,1,true);AddGoods(150020,3,true);LuaActorUseRandomBox(9799);AddGoods(6000139,1,true);AddGoods(6000140,1,true);AddGoods(6000141,1,true);AddGoods(6000142,1,true);LuaAddActorMoney(1,500000);'),
    1001180: (9798, 'AddGoods(4013107,1,true);AddGoods(9554002,1,true);AddGoods(150020,3,true);LuaActorUseRandomBox(9798);AddGoods(6018064,1,true);AddGoods(6018065,1,true);AddGoods(6018066,1,true);AddGoods(6018067,1,true);LuaAddActorMoney(1,500000);'),
    1001181: (9799, 'AddGoods(4013107,1,true);AddGoods(9554002,1,true);AddGoods(150020,3,true);LuaActorUseRandomBox(9799);AddGoods(6018056,1,true);AddGoods(6018057,1,true);AddGoods(6018058,1,true);AddGoods(6018059,1,true);LuaAddActorMoney(1,500000);'),
    1001183: (9799, 'AddGoods(4013107,1,true);AddGoods(9554002,1,true);AddGoods(150020,3,true);LuaActorUseRandomBox(9799);AddGoods(6041013,1,true);AddGoods(6042013,1,true);AddGoods(6043013,1,true);AddGoods(6044013,1,true);LuaAddActorMoney(1,500000);'),
    1001184: (9798, 'AddGoods(4013107,1,true);AddGoods(9554002,1,true);AddGoods(150020,3,true);LuaActorUseRandomBox(9798);AddGoods(6041019,1,true);AddGoods(6042019,1,true);AddGoods(6043019,1,true);AddGoods(6044019,1,true);LuaAddActorMoney(1,500000);'),
    1001316: (9866, 'AddGoods(6100152,1,true);AddGoods(6100153,1,true);AddGoods(6100154,1,true);AddGoods(6100155,1,true);AddGoods(4013108,1,true);AddGoods(9554002,1,true);LuaActorUseRandomBox(9866);LuaAddActorMoney(1,1000000);'),
    1001317: (9866, 'AddGoods(6100306,1,true);AddGoods(6100307,1,true);AddGoods(6100308,1,true);AddGoods(6100309,1,true);AddGoods(4013108,1,true);AddGoods(9554002,1,true);LuaActorUseRandomBox(9866);LuaAddActorMoney(1,1000000);'),
    1002033: (9803, 'AddGoods(9554005,3,true);AddGoods(150020,2,true);LuaActorUseRandomBox(9803);AddGoods(6000286,1,true);AddGoods(6000287,1,true);AddGoods(6000288,1,true);AddGoods(6000289,1,true);LuaAddActorMoney(1,250000);'),
    2400225: (9866, 'AddGoods(6018060,1,true);AddGoods(6018061,1,true);AddGoods(6018062,1,true);AddGoods(6018063,1,true);AddGoods(4013108,1,true);LuaAddActorMoney(1,1000000);LuaActorUseRandomBox(9866);AddGoods(9554002,1,true);'),
    2490240: (9819, 'LuaAddActorMoney(1,800000);AddGoods(150020,5,true);AddGoods(9554005,5,true);AddGoods(6000342,1,true);AddGoods(6000343,1,true);AddGoods(6000344,1,true);AddGoods(6000345,1,true);AddGoods(9554001,1,true);LuaActorUseRandomBox(9819);'),
    2490279: (9866, 'AddGoods(6003980,1,true); AddGoods(6004980,1,true); AddGoods(6005980,1,true); AddGoods(6008980,1,true); AddGoods(4013108,1,true); LuaActorUseRandomBox(9866); AddGoods(9554002,1,true); LuaAddActorMoney(1,1000000);'),
    2490289: (9866, 'AddGoods(6000516,1,true);AddGoods(6000517,1,true);AddGoods(6000518,1,true);AddGoods(6000519,1,true);AddGoods(9554002,1,true);AddGoods(9554005,3,true);AddGoods(2490057,3,true);LuaAddActorMoney(1,500000);LuaActorUseRandomBox(9866);'),
    2490299: (9866, 'AddGoods(6000073,1,true);AddGoods(6000074,1,true);AddGoods(6000075,1,true);AddGoods(6000076,1,true);AddGoods(4013108,1,true);AddGoods(9554002,1,true);LuaActorUseRandomBox(9866);LuaAddActorMoney(1,1000000);'),
    2490300: (9866, 'AddGoods(6000190,1,true);AddGoods(6000191,1,true);AddGoods(6000192,1,true);AddGoods(6000193,1,true);AddGoods(4013108,1,true);AddGoods(9554002,1,true);LuaActorUseRandomBox(9866);LuaAddActorMoney(1,1000000);'),
    3000205: (9866, 'AddGoods(8101695,1,true);AddGoods(8101696,1,true);AddGoods(8101698,1,true);AddGoods(8101697,1,true);AddGoods(4013018,1,true);LuaActorUseRandomBox(9866);LuaAddActorMoney(1,500000);AddGoods(9554002,1,true);AddGoods(9554005,2,true);'),
    2220194: (30292, 'LuaAddActorMoney(1,800000);LuaAddActorMoney(21,100);AddGoods(150020,2,true);LuaActorUseRandomBox(30292)'),
    2220493: (30323, 'LuaAddActorMoney(1,800000);LuaAddActorMoney(21,100);AddGoods(150020,2,true);LuaActorUseRandomBox(30323)'),
    2490201: (9819, 'AddGoods(4013106,1,true);AddGoods(1000928,1,true);AddGoods(2490057,5,true);AddGoods(9554005,5,true);LuaActorUseRandomBox(9819);'),
    1000880: (9638, 'LuaActorUseRandomBox(9638);AddGoods(150200,30,true);LuaAddActorMoney(1,300000);'),
    2220161: (30253, 'LuaAddActorMoney(1,800000);AddGoods(1001658,1,true);AddGoods(150020,2,true);LuaActorUseRandomBox(30253)'),
    2490517: (9893, 'AddGoods(150021,1,true); AddGoods(10701022,20,true); LuaAddActorMoney(13,10); LuaActorUseRandomBox(9893); '),
    2490770: (9935, 'AddGoods(1090111,2,true);AddGoods(1083002,5,true);LuaActorUseRandomBox(9935)'),
    2490813: (9940, 'AddGoods(1083002,3,true); LuaActorUseRandomBox(9940)'),
    2490869: (9964, 'LuaAddActorMoney(15,60); LuaActorUseRandomBox(9964)'),
    2490872: (9969, 'LuaAddActorMoney(15,60); LuaActorUseRandomBox(9969)'),
    2490894: (30281, 'LuaAddActorMoney(15,60); LuaActorUseRandomBox(30281)'),
    2490701: (9924, 'AddGoods(1082001,50,true); AddGoods(150241,10,true);LuaActorUseRandomBox(9924)'),
    2490892: (9936, 'AddGoods(150242,1,true);AddGoods(10701027,100,true);AddGoods(3000008,4,true);LuaActorUseRandomBox(9936);'),
    1001614: (9936, 'LuaAddActorMoney(1,1500000);AddGoods(10701027,30,true);LuaActorUseRandomBox(9936)'),
    1801060: (9915, 'LuaAddActorMoney(1,800000);AddGoods(10701025,15,true);AddGoods(150020,2,true);LuaActorUseRandomBox(9915)'),
    2220174: (30258, 'LuaAddActorMoney(1,2000000);LuaAddActorMoney(19,60);AddGoods(150241,10,true);AddGoods(10701027,100,true);LuaActorUseRandomBox(30258)'),
    2220179: (30258, 'LuaAddActorMoney(1,2000000);LuaAddActorMoney(19,60);AddGoods(150241,10,true);AddGoods(10701028,80,true);LuaActorUseRandomBox(30258)'),
    2490638: (9915, 'AddGoods(1000928,1,true);AddGoods(10701024,10,true);AddGoods(150020,1,true);LuaActorUseRandomBox(9915)'),
    2490835: (9944, 'AddGoods(150241,10,true);AddGoods(3000008,4,true); AddGoods(2490543,1,true);LuaActorUseRandomBox(9944)'),
    2490861: (9944, 'AddGoods(150241,10,true);AddGoods(3000008,4,true); AddGoods(10701025,50,true);LuaActorUseRandomBox(9944)'),
}
ORIGINAL_RESTORED_REWARD_BOX_POOLS = {
    1000851: 9602,
    1000584: 9181,
    3000298: 24038,
    1000557: 9165,
    1000558: 9166,
    1000559: 9167,
    1000602: 9186,
    1000604: 9188,
    1000606: 9190,
    1000607: 9191,
    1000608: 9192,
    1000611: 9195,
    1000612: 9196,
    1000613: 9197,
    1000615: 9199,
    1000618: 9202,
    1000620: 9204,
    1000621: 9205,
    1000622: 9206,
    1000631: 9213,
    1000636: 9218,
    1000645: 9224,
    1000667: 9405,
    1000707: 9507,
    1000742: 9535,
    1000743: 9536,
    1000749: 9546,
    1000852: 9603,
    1000856: 9607,
    1000857: 9608,
    1000895: 9535,
    1000896: 9536,
    1000913: 9186,
    1000914: 9188,
    1000915: 9190,
    1000916: 9192,
    1000918: 9196,
    1000933: 9665,
    1000666: 9404,
    1000665: 9403,
    1000664: 9402,
    1000663: 9401,
    1000662: 9400,

    1000726: 9519,
    1000500: 9108,
    1000501: 9109,
    1000502: 9110,
    1000510: 9118,
    1000517: 9125,
    1000575: 9104,
    1000576: 9105,
    1000577: 9106,
    1000578: 9107,
    1000714: 9514,
    1000859: 9610,
    2002036: 4019,
    2490061: 9709,
    1000624: 9208,
    1000625: 9209,
    1000627: 9211,
    1000646: 9225,
    1000712: 9512,
    1000753: 9561,
    1000758: 9570,
    1000806: 9330,
    1000807: 9331,
    1000853: 9604,
    1000894: 9641,
    1000897: 9330,
    1000898: 9331,
    1000921: 9208,
    1000922: 9209,
    1000924: 9211,
    1000673: 9410,
    1000854: 9605,
    1000934: 9666,
    1001824: 31251,
    2400111: 9588,
    2400112: 9589,
    2400113: 9590,
    2400114: 9591,
    2500068: 131,
    2500069: 132,
    2500070: 133,
}
ORIGINAL_REWARD_BOX_POOLS = {
    1000668: 9406,
    1000893: 9640,
    1000669: 9407,
    1000734: 9527,
    1000735: 9528,
    1000808: 9332,
    1000809: 9333,
    1000899: 9332,
    1000900: 9333,
    1000521: 9129,
    1000529: 9137,
    1000537: 9145,
    1000508: 9116,
    1000512: 9120,
    1000522: 9130,
    1000523: 9131,
    1000524: 9132,
    1000525: 9133,
    1000530: 9138,
    1000531: 9139,
    1000532: 9140,
    1000533: 9141,
    1000538: 9146,
    1000539: 9147,
    1000540: 9148,
    1000541: 9149,
    1000637: 9219,
    2490010: 9667,
    40103304: 14002,
    1000506: 9114,
    1000509: 9117,
    1000514: 9122,
    1000824: 9592,
    1000825: 9593,
    1000830: 9584,
    1000886: 9592,
    1000887: 9593,
    1000901: 9584,
    1000919: 9642,
    1400032: 9648,
    1400033: 9649,
    2400153: 9721,
    88250: 171,
    88306: 222,
    1000507: 9115,
    1000511: 9119,
    1000513: 9121,
    1000515: 9123,
    1000516: 9124,
    1000677: 9418,
    1000678: 9419,
    1000679: 9420,
    1000680: 9421,
    1000683: 9424,
    1000701: 9501,
    1000702: 9502,
    1000704: 9504,
    1000706: 9506,
    1000717: 9501,
    1000718: 9502,
    1000720: 9504,
    1000722: 9506,
    1000744: 9537,
    1000745: 9538,
    1000746: 9539,
    1000803: 9320,
    1000855: 9606,
    1001013: 9689,
    1001419: 9946,
    1001538: 30251,
    1002031: 9804,
    2002026: 4028,
    2002044: 9724,
    2420028: 24027,
    2490043: 9700,
    2490044: 9701,
    2490777: 9938,
    2500021: 4400,
    1000710: 9510,
    1000711: 9511,
    1090142: 30202,
    1090143: 30203,
    1090144: 30204,
    1090145: 30205,
    1090148: 30211,
    1090149: 30212,
    1090150: 30213,
    2490155: 9807,
    1000610: 9194,
    1000917: 9194,
    1000850: 9601,
    1090141: 30201,
    1000603: 9187,
    1000605: 9189,
    1000609: 9193,
    1000616: 9200,
    1000617: 9201,
    1000619: 9203,
    1000652: 9227,
    1000653: 9228,
    1000654: 9229,
    1000655: 9230,
    1000656: 9231,
    1000733: 9526,
    1000747: 9540,
    1000835: 9597,
    1000904: 9597,
    1001053: 9766,
    2490063: 9708,
    1000078: 358,
    1000079: 358,
    1000080: 359,
    1000081: 360,
    1000082: 361,
    1000297: 362,
    1000298: 363,
    1000638: 9220,
    1000639: 9221,
    1000640: 9222,
    1000641: 9223,
    1000684: 9425,
    1000700: 9500,
    1000703: 9503,
    1000705: 9505,
    1000716: 9500,
    1000719: 9503,
    1000721: 9505,
    1000727: 9520,
    1000728: 9521,
    1000729: 9522,
    1000730: 9523,
    1000731: 9524,
    1000732: 9525,
    1000930: 9662,
    1000931: 9663,
    1000932: 9664,
    1001033: 9714,
    40102091: 28038,
    40103081: 9757,
    40103082: 9758,
    40103083: 9759,
    40103084: 9760,
    40103085: 9761,
}
ORIGINAL_LEVEL_REWARD_BOXES = {
    1000751: ('if CheckActorMinLevel(71) then LuaActorUseRandomBox(9556) else if CheckActorMinLevel(61) then LuaActorUseRandomBox(9555) else if CheckActorMinLevel(51) then LuaActorUseRandomBox(9554) else if CheckActorMinLevel(41) then LuaActorUseRandomBox(9553) else LuaActorUseRandomBox(9552) end end end end', [(1, 40, 9552), (41, 50, 9553), (51, 60, 9554), (61, 70, 9555), (71, 255, 9556)]),
    1000752: ('if CheckActorMinLevel(71) then LuaActorUseRandomBox(9567) else if CheckActorMinLevel(61) then LuaActorUseRandomBox(9566) else if CheckActorMinLevel(51) then LuaActorUseRandomBox(9566) else LuaActorUseRandomBox(9565) end end end', [(1, 50, 9565), (51, 60, 9566), (61, 70, 9566), (71, 255, 9567)]),
    1000676: ('if CheckActorMinLevel(71) then LuaActorUseRandomBox(9417) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(9416) elseif CheckActorMinLevel(51) then LuaActorUseRandomBox(9415) elseif CheckActorMinLevel(41) then LuaActorUseRandomBox(9414) elseif CheckActorMinLevel(31) then LuaActorUseRandomBox(9413) end\r\n', [(1, 30, None), (31, 40, 9413), (41, 50, 9414), (51, 60, 9415), (61, 70, 9416), (71, 255, 9417)]),
    2500002: ('if CheckActorMinLevel(80) then LuaActorUseRandomBox(4009) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(4006) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(4003) elseif CheckActorMinLevel(51) then LuaActorUseRandomBox(4000) else LuaActorUseRandomBox(4030) end', [(1, 50, 4030), (51, 60, 4000), (61, 70, 4003), (71, 79, 4006), (80, 255, 4009)]),
    2500003: ('if CheckActorMinLevel(80) then LuaActorUseRandomBox(4010) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(4007) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(4004) elseif CheckActorMinLevel(51) then LuaActorUseRandomBox(4001) else LuaActorUseRandomBox(4031) end', [(1, 50, 4031), (51, 60, 4001), (61, 70, 4004), (71, 79, 4007), (80, 255, 4010)]),
    2500004: ('if CheckActorMinLevel(80) then LuaActorUseRandomBox(4011) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(4008) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(4005) elseif CheckActorMinLevel(51) then LuaActorUseRandomBox(4002) else LuaActorUseRandomBox(4032) end', [(1, 50, 4032), (51, 60, 4002), (61, 70, 4005), (71, 79, 4008), (80, 255, 4011)]),
    2500032: ('if CheckActorMinLevel(81) then LuaActorUseRandomBox(4503) elseif CheckActorMinLevel(80) then LuaActorUseRandomBox(4502) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(4501) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(4500) else LuaActorUseRandomBox(4500) end', [(1, 60, 4500), (61, 70, 4500), (71, 79, 4501), (80, 80, 4502), (81, 255, 4503)]),
    2500034: ('if CheckActorMinLevel(81) then LuaActorUseRandomBox(4518) elseif CheckActorMinLevel(80) then LuaActorUseRandomBox(4516) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(4514) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(4512) else LuaActorUseRandomBox(4510) end', [(1, 60, 4510), (61, 70, 4512), (71, 79, 4514), (80, 80, 4516), (81, 255, 4518)]),
    2500035: ('if CheckActorMinLevel(81) then LuaActorUseRandomBox(4504) elseif CheckActorMinLevel(80) then LuaActorUseRandomBox(4503) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(4501) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(4500) else LuaActorUseRandomBox(4500) end', [(1, 60, 4500), (61, 70, 4500), (71, 79, 4501), (80, 80, 4503), (81, 255, 4504)]),
    2500036: ('if CheckActorMinLevel(81) then LuaActorUseRandomBox(4539) elseif CheckActorMinLevel(80) then LuaActorUseRandomBox(4537) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(4535) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(4533) else LuaActorUseRandomBox(4531) end', [(1, 60, 4531), (61, 70, 4533), (71, 79, 4535), (80, 80, 4537), (81, 255, 4539)]),
    2500037: ('if CheckActorMinLevel(81) then LuaActorUseRandomBox(4519) elseif CheckActorMinLevel(80) then LuaActorUseRandomBox(4517) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(4515) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(4513) else LuaActorUseRandomBox(4511) end', [(1, 60, 4511), (61, 70, 4513), (71, 79, 4515), (80, 80, 4517), (81, 255, 4519)]),
    2500038: ('if CheckActorMinLevel(81) then LuaActorUseRandomBox(4503) elseif CheckActorMinLevel(80) then LuaActorUseRandomBox(4501) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(4500) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(4500) else LuaActorUseRandomBox(4500) end', [(1, 60, 4500), (61, 70, 4500), (71, 79, 4500), (80, 80, 4501), (81, 255, 4503)]),
    2500040: ('if CheckActorMinLevel(81) then LuaActorUseRandomBox(4518) elseif CheckActorMinLevel(80) then LuaActorUseRandomBox(4516) elseif CheckActorMinLevel(71) then LuaActorUseRandomBox(4514) elseif CheckActorMinLevel(61) then LuaActorUseRandomBox(4512) else LuaActorUseRandomBox(4510) end', [(1, 60, 4510), (61, 70, 4512), (71, 79, 4514), (80, 80, 4516), (81, 255, 4518)]),
}
CLIENT_POOL_SOURCE = ROOT / 'static/gifts/npc401_resources_20261112/NpcDropTableClient_Retail_rows.json'
CLIENT_POOL_SHA256 = 'e98448250de5a5c0d88446aa57678c65a316c835d015514f45f16603360b5a13'
CLIENT_POLICY_SOURCE = ROOT / 'static/mall/general_item_resources_20261112/all_item_policies_39654.json'
CLIENT_POLICY_SHA256 = '6f69074d4048c6ef7c943f82fdd612d6e25d9fd9c684cb256e715fd070792bbb'


def integer(raw,offset):return struct.unpack_from('<i',raw,offset)[0]


def boolean(raw,offset):
    value=raw[offset]
    if value not in(0,1):raise ValueError('invalid_cached_drop_boolean')
    return bool(value)


def probability(raw,offset):
    value=struct.unpack_from('<f',raw,offset)[0]
    if not math.isfinite(value)or not 0<=value<=1:raise ValueError('invalid_cached_drop_probability')
    numerator,denominator=value.as_integer_ratio()
    return dict(numerator=numerator,denominator=denominator)


def compile_pool(pool,items,policies,*,verified_bindings=None):
    raw=bytes.fromhex(pool['raw_hex'])
    if (integer(raw,0x24)!=0 or probability(raw,0x28)!=dict(numerator=1,denominator=1)
        or integer(raw,0x2c)!=0 or integer(raw,0x44)!=-1 or not pool['parcels']):
        raise ValueError('unrecovered_cached_drop_group')
    group_bound=boolean(raw,0x38);server_binding=integer(raw,0x3c);seal_binding=integer(raw,0x40);groups=[]
    for parcel_index,parcel in enumerate(pool['parcels']):
        raw=bytes.fromhex(parcel['raw_hex'])
        if (integer(raw,0x24)!=0 or probability(raw,0x28)!=dict(numerator=1,denominator=1)
            or integer(raw,0x30)!=0 or integer(raw,0x38)!=0 or not parcel['item_groups']):
            raise ValueError('unrecovered_cached_drop_parcel')
        parcel_bound=boolean(raw,0x34)
        for group_index,group in enumerate(parcel['item_groups']):
            raw=bytes.fromhex(group['raw_hex']);chance=probability(raw,0x24);rounds=integer(raw,0x28)
            if (not 1<=rounds<=100 or any(integer(raw,off)for off in(0x30,0x34,0x38,0x5c,0x60,0x64))
                or boolean(raw,0x58)or not group['items']):raise ValueError('unrecovered_cached_item_group_control')
            bound=group_bound or parcel_bound or boolean(raw,0x2c);choices=[]
            for item_index,node in enumerate(group['items']):
                raw=bytes.fromhex(node['raw_hex']);kind=integer(raw,0x24);tid=integer(raw,0x28)
                count=integer(raw,0x30);weight=integer(raw,0x3c)
                if (kind not in(0,1)or not 1<=count<=65535 or weight<=0
                    or any(integer(raw,off)for off in(0x34,0x40,0x44,0x48,0x4c))):
                    raise ValueError('unrecovered_cached_item_control')
                if items[str(tid)]['kind']!=('normal'if kind==0 else'equipment'):
                    raise ValueError('cached_reward_template_kind_mismatch')
                binding=policies[str(tid)]['binding'];item_bound=bound or boolean(raw,0x38)
                if verified_bindings is not None:
                    item_bound=verified_bindings[tid]
                elif (server_binding or seal_binding)and not(item_bound or binding==2):
                    raise ValueError('unrecovered_conditional_cached_binding')
                grant=dict(template_id=tid,count=count,bound=item_bound,binding=binding)
                choices.append(dict(index=item_index,weight=weight,grants=[grant]))
            groups.append(dict(parcel_index=parcel_index,group_index=group_index,probability=chance,rounds=rounds,
                total_weight=sum(c['weight']for c in choices),choices=choices))
    if not any(g['probability']['numerator']for g in groups):raise ValueError('no_active_cached_random_reward')
    return dict(pool_id=pool['id'],groups=groups)


def compile_cached(row,items,audit,*,restored_use_limits=None,restored_lifetimes=None,decoded_pools=None,verified_bindings=None,allow_random_counts=False,conditional_bindings=None,additional_money_types=()):
    policies=audit['item_policies'];bindings={}
    currencies=dict(MONEY)
    currencies.update({t:{5:'dangjian',11:'native_money_11',17:'martial_tokens'}[t]for t in additional_money_types})
    conditional=ORIGINAL_CONDITIONAL_REWARD_BOXES.get(row['id'])
    if conditional is not None:
        _,conditional_required,script=conditional
        condition=f'return LuaCanAddActorMoney(1,{conditional_required})'
        if (row['condition'],row['other_effect'])!=(condition,script):
            raise ValueError('original_conditional_reward_script_changed')
        row=dict(row,condition='')
    pools={r['id']:r for r in audit['npc_drop_client']['matches']}
    script=row['other_effect'];family_reward=ORIGINAL_FAMILY_REWARD_BOXES.get(row['id'])
    if family_reward is not None:
        if hashlib.sha256(script.encode()).hexdigest()!=family_reward[1]:raise ValueError('original_family_reward_script_changed')
        script,removed=FAMILY_REWARD_CALL.subn('',script)
        if removed!=1:raise ValueError('original_family_contribution_call_changed')
    offset=0;fixed=[];wallets=[];draws=[]
    while offset<len(script):
        call=CALL.match(script,offset)
        if call:
            fn,tid,count,scale,bound=call.groups();tid=int(tid);count=int(count)
            if count<=0 or scale or bound in('ture','2'):raise ValueError('unsupported_cached_fixed_call')
            if fn=='AddGoods':
                if str(tid)in policies:bindings[tid]=policies[str(tid)]['binding']
                fixed.append(dict(template_id=tid,count=count,bound=None if bound is None else bound=='true',binding=bindings[tid]))
            else:
                if (tid not in currencies and not(tid==21 and row['id']in ORIGINAL_MIXED_REWARD_BOXES))or bound=='false':raise ValueError('unrecovered_cached_currency')
                wallets.append(dict(currency=currencies[tid]if tid in currencies else 'villa_shells',count=count))
            offset=call.end();continue
        call=RANDOM.match(script,offset)
        if call is None:raise ValueError('unsupported_cached_random_statement')
        pool_id=int(call[1])
        if pool_id in pools:draws.append(compile_pool(pools[pool_id],items,policies,verified_bindings=verified_bindings))
        elif decoded_pools is not None and pool_id in decoded_pools:
            draws.append(compile_decoded_pool(decoded_pools[pool_id],items,policies,item_template=row['id'],allow_random_counts=allow_random_counts,
                conditional_bindings=None if conditional_bindings is None else conditional_bindings.get(pool_id)))
        else:raise ValueError('cached_random_pool_missing')
        offset=call.end()
    if not draws:raise ValueError('no_cached_random_call')
    if row['extra_type']!=0:raise ValueError('unrecovered_cached_source_extra_effect')
    possible=[*fixed,*[g for pool in draws for group in pool['groups']for c in group['choices']for g in c['grants']]]
    cached_wallets=[g for pool in draws for group in pool['groups']for c in group['choices']for g in c.get('wallet_grants',[])]
    required={str(row['id']),*[str(g['template_id'])for g in possible]}
    bindings.update((int(key),policies[key]['binding'])for key in required if key in policies)
    # A pool may contain hundreds of possibilities but only award one per
    # round. Validate all possibilities without mistaking them for one cart.
    result=None
    if not possible:
        result=compile_row(dict(row,other_effect=f'AddGoods({row["id"]},1,true)'),items,bindings)
    for start in range(0,len(possible),350):
        script_part=';'.join(f'AddGoods({g["template_id"]},{g["count"]}'+(''if g['bound']is None else ','+str(g['bound']).lower())+')'for g in possible[start:start+350])
        result=compile_row(dict(row,other_effect=script_part),items,bindings)
    restored_use_limits={}if restored_use_limits is None else restored_use_limits
    restored_lifetimes={}if restored_lifetimes is None else restored_lifetimes
    lifetime_fields=tuple(f for f in LIFETIME if f!='count_limit_id')
    from timed_fashion_catalog import aliases
    timed=aliases()
    for key in required:
        if key not in policies:raise ValueError('unrecovered_cached_reward_lifetime_or_limit')
        policy=policies[key]
        lifetime={f:policy[f] for f in lifetime_fields}
        if any(lifetime.values()) and lifetime!=restored_lifetimes.get(key):
            compatibility=timed.get(key)
            if (compatibility is None or policy['expire_type']!=3 or policy['expire_duration']!=compatibility['duration']
                or any(policy[f]for f in ('expire_type2','expire_duration2','expire_cron_bytes','expire_cron2_bytes'))):
                raise ValueError('unrecovered_cached_reward_lifetime_or_limit')
        if policy['count_limit_id']and restored_use_limits.get(int(key))!=policy['count_limit_id']:
            raise ValueError('unrecovered_cached_reward_lifetime_or_limit')
    result.update(script=row['other_effect'],mode='native_cached_random',grants=fixed,wallet_grants=wallets,
        cached_pools=draws,batch_max=1,
        policy='Offline complete normal cached groups: independent configured group probabilities and weighted rounds. Use explicit cached reward binding; unknown conditional binding, independent-drop controls and other effects stay disabled.')
    if cached_wallets:result['cached_wallets']=cached_wallets
    if any(g['currency']=='bound_silver'for g in (*wallets,*cached_wallets)):result['wallet_capacity_checks']=[bound_silver_capacity(audit['money_limits'])]
    if any(g['currency']=='tiankui'for g in (*wallets,*cached_wallets)):
        result.setdefault('wallet_capacity_checks',[]).append(gift_money_capacity(audit['money_limits'],9))
    if any(g['currency']=='qingmei_tokens'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(qingmei_capacity(audit['money_limits']))
    if any(g['currency']=='langwen_smelt_points'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(langwen_smelt_capacity(audit['money_limits']))
    if any(g['currency']=='shenbing_soul'for g in wallets) and conditional is None and family_reward is None:
        result.setdefault('wallet_capacity_checks',[]).append(gift_money_capacity(audit['money_limits'],13))
    if conditional is not None:
        result['condition']=condition
        result['wallet_capacity_checks']=[bound_silver_capacity(audit['money_limits'],conditional_required)]
        if any(g['currency']=='shenbing_soul'for g in wallets):
            result['wallet_capacity_checks'].append(gift_money_capacity(audit['money_limits'],13))
    if any(g['currency']=='villa_shells'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(gift_money_capacity(audit['money_limits'],21))
    if family_reward is not None:
        result['family_contribution']=family_reward[0]
        result.setdefault('wallet_capacity_checks',[]).append(gift_money_capacity(audit['money_limits'],13))
        result['policy']+=' Family contribution is committed to the current guild with all rewards; the local handler retains the whole gift until guild membership is available.'
    if any(g['currency']=='native_money_11'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(gift_money_capacity(audit['money_limits'],11))
    if any(g['currency']=='martial_tokens'for g in wallets):
        result.setdefault('wallet_capacity_checks',[]).append(gift_money_capacity(audit['money_limits'],17))
    if any(g['currency']=='dangjian'for g in wallets):
        limits=audit['money_limits']
        if [r['level']for r in limits]!=list(range(1,201))or any(struct.unpack_from('<q',bytes.fromhex(r['raw_hex']),0x78)[0]for r in limits):
            raise ValueError('unsupported_original_dangjian_limits')
    return result


def draw_cached(row,randbelow,*,include_wallets=False):
    if any('parcel_choice'in pool for pool in row['cached_pools']):
        from gift_parcel_choice_rules import draw_choice
        return draw_choice(row,randbelow,include_wallets=include_wallets)
    planned=[(g,1)for g in row['grants']];outcomes=[];wallets=[]
    for pool in row['cached_pools']:
        if 'parcels'in pool:
            from gift_hunyuan_box_rules import draw_pool
            grants,rolls=draw_pool(pool,randbelow)
            planned.extend(grants);outcomes.extend(rolls)
            continue
        for group in pool['groups']:
            chance=group['probability'];n,d=chance['numerator'],chance['denominator']
            if n==0 or n<d and randbelow(d)>=n:continue
            for _ in range(group['rounds']):
                ticket=randbelow(group['total_weight'])
                for choice in group['choices']:
                    if ticket<choice['weight']:break
                    ticket-=choice['weight']
                planned.extend((dict(g,count=g['count']+randbelow(g['random_count']+1)),1)
                               if g.get('random_count')else(g,1)for g in choice['grants'])
                wallets.extend(choice.get('wallet_grants',[]))
                outcomes.append(dict(pool_id=pool['pool_id'],parcel_index=group['parcel_index'],
                    group_index=group['group_index'],item_index=choice['index']))
    if include_wallets:return planned,outcomes,wallets
    if wallets:raise ValueError('cached_currency_draw_requires_wallet_receiver')
    return planned,outcomes


def compile_level_cached(row,items,audit,*,decoded_pools,restored_lifetimes):
    script,branches=ORIGINAL_LEVEL_REWARD_BOXES[row['id']]
    if row['other_effect']!=script or row['condition'] or row['batch_max']!=1:
        raise ValueError('Original level reward box script changed')
    variants=[]
    for minimum,maximum,pool in branches:
        if pool is None:
            policy=audit['item_policies'][str(row['id'])]
            if policy['count_limit_id'] or {f:policy[f]for f in LIFETIME[:-1]}!=restored_lifetimes[str(row['id'])]:
                raise ValueError('Original empty level branch lifetime changed')
            rule=compile_row(dict(row,other_effect=f"AddGoods({row['id']},1,true)"),items,{row['id']:policy['binding']})
            rule.update(grants=[],mode='native_simple_rewards',wallet_grants=[],batch_max=1,empty_level_branch=True)
        else:
            rule=compile_cached(dict(row,other_effect=f'LuaActorUseRandomBox({pool})'),items,audit,decoded_pools=decoded_pools,restored_lifetimes=restored_lifetimes)
        rule['script']=script
        variants.append(dict(min_level=minimum,max_level=maximum,rule=rule))
    return dict(variants[-1]['rule'],level_variants=variants)


def apply_cached_rules(doc):
    rows=json.loads((ROOT/'static/gifts/item_gift_rows.json').read_bytes())['items']
    items=json.loads((ROOT/'static/mall/item_catalog.json').read_bytes())['items']
    audit=json.loads((ROOT/'static/mall/original_resource_audit_20261111.json').read_bytes())
    if audit['schema']!='tianya-mall-original-resource-audit-v1'or not audit['read_only']:
        raise ValueError('Original cached random resource evidence missing')
    decoded_pools=load_decoded_pools()
    select_source=json.loads((ROOT/'static/gifts/choice_bag_resources_20261101_103857.json').read_bytes())
    audit['item_policies']['18041310']=select_source['item_policies']['18041310']
    shenjian=str(SHENJIAN_ITEM)
    row=rows[shenjian]
    if row['other_effect']!=f'LuaActorUseRandomBox({SHENJIAN_POOL})' or row['batch_max']!=1:
        raise ValueError('Original Shenjian item use changed')
    doc['items'][shenjian]=compile_cached(row,items,audit,decoded_pools={SHENJIAN_POOL:load_shenjian_pool()})
    doc['unsupported'].pop(shenjian,None)
    first_purchase = str(FIRST_PURCHASE_ITEM)
    row = rows[first_purchase]
    if (row['condition'] != f'return LuaCanActorUseRandomBox({FIRST_PURCHASE_POOL})'
            or row['other_effect'] != f'LuaActorUseRandomBox({FIRST_PURCHASE_POOL})'
            or row['batch_max'] != 1):
        raise ValueError('Original first purchase box use changed')
    raw = FIRST_PURCHASE_POLICY_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != FIRST_PURCHASE_POLICY_SHA256:
        raise ValueError('Original first purchase box item policy evidence changed')
    normal_policies = json.loads(raw)
    policies = audit['item_policies'].copy()
    for key in (first_purchase, '9554015'):
        policy = normal_policies[key]
        if policy['expire_cron'] or policy['expire_cron2']:
            raise ValueError('Unrecovered first purchase box expiry schedule')
        policies[key] = dict(policy, expire_cron_bytes=0, expire_cron2_bytes=0)
    # Inventory capacity and consumption are checked together at the gift commit.
    rule = compile_cached(dict(row, condition=''), items, dict(audit, item_policies=policies),
                          decoded_pools={FIRST_PURCHASE_POOL: load_first_purchase_pool()})
    doc['items'][first_purchase] = rule
    doc['unsupported'].pop(first_purchase, None)
    relief = json.loads((ROOT/'static/mall/welcome_relief_box_pool_20261120.json').read_bytes())
    pool = relief['pool']
    key = str(WELCOME_RELIEF_BOX)
    row = rows[key]
    if (relief['schema'] != 'original-welcome-relief-box-pool-v1' or relief['box'] != WELCOME_RELIEF_BOX
            or pool['m_nId'] != WELCOME_RELIEF_POOL or row['batch_max'] != 1
            or row['other_effect'] != f'LuaActorUseRandomBox({WELCOME_RELIEF_POOL})'):
        raise ValueError('Original welcome relief box use changed')
    rule = compile_cached(row, items, audit, decoded_pools={WELCOME_RELIEF_POOL: pool},
                          restored_use_limits=WELCOME_RELIEF_LIMITS)
    group, = rule['cached_pools'][0]['groups']
    if (group['probability'] != dict(numerator=1, denominator=1) or group['rounds'] != 1
            or [choice['weight'] for choice in group['choices']] != [1, 1, 1]
            or [(g['template_id'], g['count'], g['bound']) for g in reward_grants(rule)]
               != [(tid, 1, True) for tid in WELCOME_RELIEF_LIMITS]):
        raise ValueError('Original welcome relief box rewards changed')
    doc['items'][key] = rule
    doc['unsupported'].pop(key, None)
    for tid, (pool_id, bindings) in (DYE_BOX_REWARDS | HOME_MATERIAL_BOX_REWARDS).items():
        key = str(tid)
        row = rows[key]
        if row['other_effect'] != f'LuaActorUseRandomBox({pool_id})' or row['batch_max'] != 1:
            raise ValueError('Original item use changed for a box with verified reward binding')
        rule = compile_cached(row, items, audit, verified_bindings=bindings)
        if {grant['template_id'] for grant in reward_grants(rule)} != bindings.keys():
            raise ValueError('Original rewards changed for a box with verified reward binding')
        doc['items'][key] = rule
        doc['unsupported'].pop(key, None)
    raw = CLIENT_POOL_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != CLIENT_POOL_SHA256:
        raise ValueError('Original client box pool evidence changed')
    pool_ids = {definition[0] for definition in CLIENT_BOXES.values()} | set(ORIGINAL_REWARD_BOX_POOLS.values()) | set(ORIGINAL_RESTORED_REWARD_BOX_POOLS.values()) | {definition[0] for definition in ORIGINAL_MIXED_REWARD_BOXES.values()} | {definition[0] for definition in ORIGINAL_CONDITIONAL_REWARD_BOXES.values()}
    pool_ids.update(pool for _,branches in ORIGINAL_LEVEL_REWARD_BOXES.values()for _,_,pool in branches if pool is not None)
    pool_ids.update(int(RANDOM.search(rows[str(tid)]['other_effect'])[1])for tid in ORIGINAL_FAMILY_REWARD_BOXES)
    pool_ids.update(pool for pools,_ in CLIENT_CLOSED_BOX_BATCH.values() for pool in pools)
    client_pools = {pool['m_nId']: pool for pool in json.loads(raw) if pool['m_nId'] in pool_ids}
    raw = CLIENT_POLICY_SOURCE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != CLIENT_POLICY_SHA256:
        raise ValueError('Original client box item policy evidence changed')
    client_policies = json.loads(raw)
    for tid, (pool_id, cooldown, weights) in CLIENT_BOXES.items():
        key = str(tid)
        row = rows[key]
        script = f'LuaActorUseRandomBox({pool_id})' + (';' if tid in (1801057, 1801058, 1002154, 2490733) else '')
        min_level = 30 if tid == 88302 or tid in UNBOUND_ROUND_BOX_REWARDS else 10 if tid == 1000812 else 1
        if (row['other_effect'], row['min_level'], row['max_level'], row['batch_max'],
                row['cooldown'], row['active_open']) != (script, min_level, 0, 1, cooldown, 0):
            raise ValueError(f'Original client box use limits changed: {tid}')
        pool = client_pools[pool_id]
        required = {key, *(str(node['m_nItemId']) for parcel in pool['m_vecNpcDropParcels']
                           for group in parcel['m_vecNpcDropItemGroups'] for node in group['m_vecNpcDropItems'])}
        local_audit = dict(audit, item_policies={item: client_policies[item] for item in required})
        rule = compile_cached(row, items, local_audit, decoded_pools=client_pools)
        groups = rule['cached_pools'][0]['groups']
        if (rule['binding'] != (0 if tid == 1000812 or tid in UNBOUND_ROUND_BOX_REWARDS else 2)
                or len(groups) != (2 if tid in (2490380, 2490554, 2490871) else 1)
                or groups[0]['probability'] != dict(numerator=1, denominator=1) or groups[0]['rounds'] != 1
                or tuple(choice['weight'] for choice in groups[0]['choices']) != weights
                or (tid not in (1001049, 1001050) and tid not in UNBOUND_ROUND_BOX_REWARDS
                    and any(grant['bound'] is not True for grant in reward_grants(rule)))):
            raise ValueError(f'Original client box rewards changed: {tid}')
        if tid in (1001049, 1001050):
            if [choice['grants'] for choice in groups[0]['choices']] != [
                    [dict(template_id=reward, count=1, bound=reward not in BIANSHI_UNBOUND_REWARDS, binding=0)]
                    for reward in BIANSHI_REWARDS]:
                raise ValueError(f'Original Bianshi box mixed-binding rewards changed: {tid}')
        if tid in UNBOUND_ROUND_BOX_REWARDS:
            if groups[0]['choices'] != [dict(index=0, weight=1, grants=[dict(
                    template_id=UNBOUND_ROUND_BOX_REWARDS[tid], count=1, bound=False, binding=0)])]:
                raise ValueError(f'Original round Bianshi box unbound reward changed: {tid}')
        if tid in (2490380, 2490554):
            bonus = groups[1]
            if (bonus['probability'] != dict(numerator=13421773, denominator=134217728)
                    or bonus['rounds'] != 1 or bonus['total_weight'] != 1
                    or len(bonus['choices']) != 1 or bonus['choices'][0]['weight'] != 1
                    or [(grant['template_id'], grant['count'], grant['bound'])
                        for grant in bonus['choices'][0]['grants']] != [(1082001, 50, True)]):
                raise ValueError('Original Shenbing bag independent reward changed')
        if tid == 2490871:
            bonus = groups[1]
            if (bonus['probability'] != dict(numerator=5368709, denominator=268435456)
                    or bonus['rounds'] != 1 or bonus['total_weight'] != 12
                    or tuple(choice['weight'] for choice in bonus['choices']) != (2,) * 6
                    or [(grant['template_id'], grant['count'], grant['bound'])
                        for choice in bonus['choices'] for grant in choice['grants']]
                       != [(reward, 1, True) for reward in (1081501, 1081502, 1081503, 1081601, 1081602, 1081603)]):
                raise ValueError('Original Shenbing bag rare group changed')
        doc['items'][key] = rule
        doc['unsupported'].pop(key, None)
    for tid, pool_id in ORIGINAL_REWARD_BOX_POOLS.items():
        key = str(tid)
        row = rows[key]
        if row['other_effect'].rstrip(';') != f'LuaActorUseRandomBox({pool_id})':
            raise ValueError(f'Original reward box script changed: {tid}')
        rule = compile_cached(row, items, dict(audit, item_policies=client_policies), decoded_pools=client_pools)
        doc['items'][key] = rule
        doc['unsupported'].pop(key, None)
    from native_item_lifetime import rules as lifetime_rules
    # Older lifetime evidence encodes empty Cron arrays as []; decoded policies use byte count 0.
    restored={key:{field:row[field] or 0 for field in LIFETIME[:-1]}for key,row in lifetime_rules().items()}
    for tid,(expected_pool_ids,expected_row_sha256)in CLIENT_CLOSED_BOX_BATCH.items():
        key=str(tid);row=rows[key]
        row_sha256=hashlib.sha256(json.dumps(row,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if row_sha256!=expected_row_sha256:
            raise ValueError(f'Original client cached gift row changed: {tid}')
        if (tuple(map(int,RANDOM.findall(row['other_effect'])))!=expected_pool_ids
                or (row['active_open'],row['use_num'],row['batch_max'])!=(0,1,1)):
            raise ValueError(f'Original client cached gift use changed: {tid}')
        if any(pool_id not in client_pools for pool_id in expected_pool_ids):
            raise ValueError(f'Original client cached gift pool missing: {tid}')
        rule=compile_cached(row,items,dict(audit,item_policies=client_policies),
                            decoded_pools=client_pools,restored_lifetimes=restored)
        if [pool['pool_id']for pool in rule['cached_pools']]!=list(expected_pool_ids):
            raise ValueError(f'Compiled client cached gift pools changed: {tid}')
        doc['items'][key]=rule
        doc['unsupported'].pop(key,None)
    for tid,pool_id in ORIGINAL_RESTORED_REWARD_BOX_POOLS.items():
        key=str(tid);row=rows[key]
        if row['other_effect'].rstrip(';')!=f'LuaActorUseRandomBox({pool_id})':
            raise ValueError(f'Original restored reward box script changed: {tid}')
        doc['items'][key]=compile_cached(row,items,dict(audit,item_policies=client_policies),decoded_pools=client_pools,restored_lifetimes=restored)
        doc['unsupported'].pop(key,None)
    for tid in ORIGINAL_FAMILY_REWARD_BOXES:
        key=str(tid)
        doc['items'][key]=compile_cached(rows[key],items,dict(audit,item_policies=client_policies),decoded_pools=client_pools,restored_lifetimes=restored)
        doc['unsupported'].pop(key,None)
    for tid in ORIGINAL_LEVEL_REWARD_BOXES:
        key=str(tid)
        doc['items'][key]=compile_level_cached(rows[key],items,dict(audit,item_policies=client_policies),decoded_pools=client_pools,restored_lifetimes=restored)
        doc['unsupported'].pop(key,None)
    for tid, (pool_id, required, script) in ORIGINAL_CONDITIONAL_REWARD_BOXES.items():
        key=str(tid)
        row=rows[key]
        rule=compile_cached(row,items,dict(audit,item_policies=client_policies),decoded_pools=client_pools)
        doc['items'][key]=rule
        doc['unsupported'].pop(key,None)
    for tid, (pool_id, script) in ORIGINAL_MIXED_REWARD_BOXES.items():
        key = str(tid)
        row = rows[key]
        if row['other_effect'] != script:
            raise ValueError(f'Original mixed reward box script changed: {tid}')
        rule = compile_cached(row, items, dict(audit, item_policies=client_policies), decoded_pools=client_pools, restored_lifetimes=restored)
        doc['items'][key] = rule
        doc['unsupported'].pop(key, None)
    pending=reward_item_roots(ROOT/'static/mall');seen=set()
    while pending:
        key=pending.pop()
        if key in seen:continue
        seen.add(key);rule=doc['items'].get(key)
        if rule is None or rule.get('mode')=='offline_guaranteed_only':
            row=rows.get(key)
            if row is None or 'LuaActorUseRandomBox('not in row['other_effect']:continue
            try:compiled=compile_cached(row,items,audit,decoded_pools=decoded_pools)
            except ValueError:
                if rule is None:continue
            else:
                rule=compiled;doc['items'][key]=rule;doc['unsupported'].pop(key,None)
        pending.update(str(g['template_id'])for g in reward_grants(rule))
