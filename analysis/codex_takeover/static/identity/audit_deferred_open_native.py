"""Offline original-native/Flash evidence only; no process or production writes."""
from pathlib import Path
import contextlib,hashlib,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
sys.path.insert(0,str(HERE.parent/'mall'))
import current_listen_static as n
from dis_gfx_abc import dis as abc_dis

RANGES=[
 (0x1d6de53,0x48),(0x1d6f235,0x16),(0x32dd570,0x20a),
 (0x32dbab8,0x27),(0x32dbef8,0x20),(0x32ed610,0xd8),
 (0x2b68673,0x77),(0x2b6bbb0,0xd1),(0x2b69d30,0xf7),
 (0x2b6a710,0x2a0),(0x32d9620,0x62),(0x2fa59d9,0x11),(0x32db097,9),
]
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def call_target(va):
 raw=n.rd(va,5)
 if raw[:1]!=b'\xe8':raise ValueError('retained direct-call evidence differs')
 return va+5+struct.unpack('<i',raw[1:])[0]
def build():
 abcpath=HERE.parent/'npc/NpcShopPanel.abc.json';binpath=HERE.parent/'npc/NpcShopPanel.bin'
 abc=json.loads(abcpath.read_text(encoding='utf8'))[0]['abc']
 tags={i+1:hex(n.IB+struct.unpack_from('<I',n.rd(0x1d70288,44),i*4)[0])for i in range(11)}
 checks={
  'action1_entry':tags[1]=='0x1d6dedd','action9_entry':tags[9]=='0x1d6de7a',
  'default_open_to_stock_and_open':call_target(0x1d6f245)==0x32dd570,
  'stock_objects_then_standard_open':call_target(0x32dd73e)==0x32db880,
  'broader_catalog_initialization':call_target(0x2fa59e5)==0x32dabf0,
  'catalog_membership_initialize':call_target(0x32db09b)==0x32db0d0,
  'vtable_show_callback':struct.unpack('<Q',n.rd(0x568ab80+0x170,8))[0]==0x2b69d30,
  'vtable_page_rebind':struct.unpack('<Q',n.rd(0x568ab80+0x268,8))[0]==0x2b6a710,
 }
 if not all(checks.values()):raise ValueError('original fixed-build chain does not match')
 with (HERE/'deferred_open_native_disassembly.txt').open('w',encoding='utf8')as f,contextlib.redirect_stdout(f):
  print('Historical saved native capture, NOT live bytes. EXE',sha(n.EXE_PATH))
  for va,size in RANGES:n.dis(va,size)
 with (HERE/'deferred_open_flash_disassembly.txt').open('w',encoding='utf8')as f:
  for mid in(20,29,260,266,272):
   f.write('METHOD '+str(mid)+' '+str(abc['methods'][mid])+'\n'+abc_dis(abc,mid)+'\n')
 result=dict(schema='local-supplies-deferred-first-open-original-native-audit-v1',
  read_only=True,live_process_read=False,live_native_call=False,live_input=False,
  production_source_modified=False,new_ffi_added=False,
  sources={'exe_sha256':sha(n.EXE_PATH),'saved_native_capture_sha256':hashlib.sha256(n.DUMP).hexdigest(),
   'npc_shop_panel_bin_sha256':sha(binpath),'npc_shop_panel_abc_sha256':sha(abcpath)},
  structural_checks=checks,tag_dispatch=tags,
  stock_sync=dict(tag=9,entry='1D6DE7A',manager_consumer='32E7670',cache_consumer='32E7860',
   event='ON_SHOP_ITEMS_SERVER_DATA_SYNC',subscription='2B68673..2B686E4',callback='2B6BBB0',
   full_rebuild_condition='currentShop(manager+127A8) == dword(global[67F0978]+C0)',
   actual_special_shop_value=None,
   eligible_rebuild_calls=['32D9620(manager+127A8)','NpcShopPanel.v268(this,false)'],
   otherwise='Only update existing ten slot objects 0x304..0x30D, v148; no working-list rebuild.'),
  standard_open=dict(tag=1,entry='1D6DEDD',default_branch='1D6F235..245 ->32DD570',
   sequence=['32DD570 loops stock rows using32D8720, populates native item objects/prices',
    '32DD73E ->32DB880(manager,newShopInfo)',
    '32DBAC2 ->32DD290(manager+127A8,newShopInfo), copies target shopID',
    'normal type1 branch32DBEF8 ->32ED610, toggles panel visibility through v160/v168',
    'OnShow2B69D30 ->32D9620(currentShopInfo), then v268(this,true)',
    'v268 at original vtable568AB80 is2B6A710, rebinds ten slots from manager working-list'],
   working_list=['manager+127E8 begin','manager+127F0 end'],current_page='manager+127DC'),
  catalogue=dict(initialization='2FA59E5 ->32DABF0 ->32DB09B ->32DB0D0',
   note='Existing cache can be prepared before target shop is current; wait for original node, do not invent a node.',
   tag9_seed='Optional original stock initialization fallback only; not a proof that missing member entries are inserted.'),
  flash=dict(reset_panel_method=266,reset_panel_effect='NpcShopBuy.visible=true; InitBuy only resets curPage=1; hide batchBuySplit',
   init_buy_method=20,button_bar_method=272,
   note='These Flash methods do not rebuild native working-list or populate newly added native item slots.'),
  recommended_policy=dict(name='hold-first-open-until-owned-directory-ready',new_ffi_required=False,
   phase1='Validate actual original NPC open request; hold its one original action1. Queue truthful notice and bounded prepare_open scope.',
   phase2='On owned main UI tick, prepare only fixed3023/four source-backed entries; may read cache while currentShop differs.',
   lookup='Always dynamically require actual currentShop3023 + original caller/owner/cohort. Do not wait for a later active-phase ACK.',
   phase3='On matching fresh directory-ready proof, revalidate request and send original action1 ONCE with current complete stocks.',
   purchase='Reject purchase until actual first action1 has been sent; prepared directory alone is not an opened shop.',
   cancellations=['timeout','owner/role/map/scene change','NPC too far or foreign shop request','source/cohort/guard mismatch'],
   root_reported_bound_seconds=10,
   optional_seed='At most one tag9 as fallback, no repeated action1/toggle and no fake UI event.'),
  limitations=['Current special-shop global value was not read. Its static equality gate is proven, not the live value.',
   'Latest first-open fix is owned/implemented/tested by root. This audit has not executed it or claimed visual acceptance.',
   'Any future direct refresh FFI would require separately fenced live panel pointer/visibility; it is unnecessary for deferred first-open.'])
 (HERE/'deferred_open_native_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
 return result
if __name__=='__main__':
 doc=build();print(json.dumps({'structural_checks':doc['structural_checks'],'new_ffi_added':False,'live_process_read':False},ensure_ascii=False))
