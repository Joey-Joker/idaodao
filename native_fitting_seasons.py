"""神明册缩略图默认只浏览；按住 Ctrl/Shift 单击 S1..S6 或原 S7「前往神池」按钮才按所选期重建神池面板。
源处理器须先于共享编译器注册。"""
import hashlib
import json
from pathlib import Path

from offline_game_path import resolve_client_exe

HERE = Path(__file__).resolve().parent
EXE_SHA = 'e551b79600fc0b4a210905c07ae7ca75b261db5c6cee9c09bdbfa3ef09009063'
SOURCE = HERE / 'static/dungeons/event_chain/common_logic/Common_169888652.lua'
SOURCE_SHA = '467f74dcf27671ea3883d19ae5dec5296688bf38582021e50726928e05da441a'
PAIRS = ((16,19),(22,23),(26,27),(28,29),(32,33),(34,35),(36,37))
TASKS = (379,508,526,586,629,748,751)


def configuration():
    catalog = json.loads((HERE / 'static/fitting_lottery/runtime_catalog.json').read_text('utf8'))
    seasons = []
    for index, (point, bound) in enumerate(PAIRS):
        rows = [catalog['lucky_draw'][str(i)] for i in (point,bound)]
        configs = [catalog['configs'][str(row['nOneSSRId'])] for row in rows]
        seasons.append(dict(season=index+1,task=TASKS[index],pair=[point,bound],
                            shop=rows[0]['nExchangeShopId'],
                            # 保留原 S6/S7 数组项位置，历史项追加，默认仍选 S7。
                            lua_index=(index+2 if index<5 else index-5),
                            rare=[c['nGuaranteeArray'][0] for c in configs],
                            normal=[max(c['nCountGuaranteeArray']) for c in configs]))
    return dict(exe_sha256=EXE_SHA,seasons=seasons)


def replacement_source():
    original = SOURCE.read_bytes()
    if len(original)!=45217 or hashlib.sha256(original).hexdigest()!=SOURCE_SHA:
        raise ValueError('神池原 Lua 完整源字节不匹配')
    # RN/RX/LN/LX 均来自原 FittingLotteryUnlockPanel 的 SUFFIX 常量。
    # 使用原神明册同一期的服装/坐骑图片、名称和预览，不借用 S7 内容。
    suffix = '''
do
 local function card(book,side,suffix,index)
  local part=book[side]
  local item=part.cfg[index]
  return {img=book.mainImg..suffix..".png",videoID=0,
   desc=part.cfg[index].unlockRewards[1].desc,autoFitting=(side=="right"),
   allowFitting=true,isRide=(side=="left"),
   item={{isSet=item.isSet,fashionID=item.fashionID}}}
 end
 local function historic(season,point,bound,dqRare,bdRare,dqNormal,bdNormal)
  local book=FittingUnlockConfig[season]
  assert(book.luckyDrawID==point,"offline fitting season/book mismatch")
  return {LuckyDrawID={point,bound},
   RareItemCards={card1={card(book,"right","_RN",1),card(book,"right","_RX",2)},
                  card2={card(book,"left","_LN",1),card(book,"left","_LX",2)}},
   DQNormalItems={},BDNormalItems={},DQRareItemCards={},BDRareItemCards={},
   BackgroundId=LuaCfg[2].BackgroundId,EnvName=LuaCfg[2].EnvName,Effect=LuaCfg[2].Effect,
   DQRareCnt=dqRare,BDRareCnt=bdRare,DQNormalCnt=dqNormal,BDNormalCnt=bdNormal}
 end
 assert(#LuaCfg==2 and LuaCfg[1].LuckyDrawID[1]==34 and LuaCfg[2].LuckyDrawID[1]==36,
  "offline fitting original seasons mismatch")
'''
    for s in configuration()['seasons'][:5]:
        values = [s['season'],*s['pair'],*s['rare'],*s['normal']]
        suffix += ' LuaCfg[%d]=historic(%s)\n' % (s['lua_index']+1,','.join(map(str,values)))
    return original + (suffix+'end\n').encode('utf8')


def processor_configuration():
    original = SOURCE.read_bytes()
    replacement = replacement_source()
    return dict(id='original-fitting-seven-seasons-v1',policy='offline-seven-seasons-original-book-selection',
                calls=[dict(return_va=0x21082b6,call_va=0x21082b1,expected='e8ea966801'),
                       dict(return_va=0x2246b86,call_va=0x2246b81,expected='e81aae5401')],
                original=list(original),replacement=list(replacement),source_sha256=SOURCE_SHA,
                replacement_sha256=hashlib.sha256(replacement).hexdigest())


def processor_source():
    registry = (HERE / 'native_lua_source_processors.js').read_text('utf8')
    spec = json.dumps(processor_configuration(),separators=(',',':'))
    return registry+'\n;{const result=globalThis.__offlineLuaSourceProcessors.register('+spec+');if(!result.ok)throw Error("fitting season source processor: "+JSON.stringify(result));}\n'


def build_hook():
    exe = resolve_client_exe()
    if hashlib.sha256(exe.read_bytes()).hexdigest()!=EXE_SHA:
        raise ValueError('神池七期客户端 SHA256 不匹配')
    return (HERE / 'native_fitting_seasons.js').read_text('utf8').replace(
        '__FITTING_SEASONS_CONFIG__',json.dumps(configuration(),separators=(',',':')))
