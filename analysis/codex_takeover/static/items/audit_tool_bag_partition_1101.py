"""Pure saved-native/resource audit of the same-container special bag UI."""
from pathlib import Path
import sys,json,hashlib,contextlib,io,struct
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import current_listen_static as s
HERE=Path(__file__).resolve().parent;CORE=HERE.parents[1]
catalog_path=CORE/'static/mall/item_catalog.json'
catalog=json.loads(catalog_path.read_text(encoding='utf-8'))['items']
stream=io.StringIO()
with contextlib.redirect_stdout(stream):
 print('Saved native only. Dump SHA256',hashlib.sha256(s.DUMP).hexdigest())
 for va,size in [(0x4b518d8,0x71),(0x4b5d417,0x27),(0x4b5d4da,0x27),
                 (0x1d3a990,0x24),(0x1e73e10,0xfe5),(0x1e73557,0x51),
                 (0x1e75610,0x2f6)]:s.dis(va,size)
native=stream.getvalue();(HERE/'tool_bag_partition_native_1101.txt').write_text(native,encoding='utf-8')
assert struct.unpack('<d',s.rd(0x582f6a8,8))[0]==300.
rows={}
for kind in (23,28):
 matches=[r for r in catalog.values() if r.get('ext_param_type')==kind]
 rows[str(kind)]={'symbol':'ITEM_EXT_KIND_FOOD' if kind==23 else 'ITEM_EXT_KIND_PLANT_CROP',
                 'count_in_captured_catalog':len(matches),
                 'examples':[{k:r.get(k) for k in ('template_id','name','kind','ext_param_type','stack_limit')} for r in matches[:12]]}
report=dict(scope='Read-only saved-native and retained catalog, no live/save changes',
 original_field={'name':'nExtParamType','offset':0x284,'registration':'0x4b51905'},
 catalog_source=str(catalog_path),catalog_sha256=hashlib.sha256(catalog_path.read_bytes()).hexdigest(),
 special_types=rows,container=2,ordinary='[0,capacity)',special='[capacity,capacity+300)',
 native_special_indices='[capacity+51,capacity+351)',
 ui={'open_message':'OPEN_TOOL_BAG_MSG','as_method':'ShowToolBag','object_path':'%s.toolBagWin',
     'open_evidence':['0x1e7356b','0x1e7358c','0x1e7359b'],
     'ordinary_capacity_passed_from_bag_component':'0x1d3a9a3..1d3a9af',
     'grid_builder':'0x1e73e10',
     'SetBagGrid_fixed_special_count':300,
     'SetBagGrid_fixed_count_evidence':'0x1e73f59 reads double300 at0x582f6a8, call0x1e73fa1',
     'panel_capacity_field':0x110,'panel_capacity_store':'0x1e74d05',
     'visible_extra_grid_iteration':'0x1e7578e..0x1e75854',
     'restriction':'Only occupied special cells participate in toolBagWin filtering; original food/crop routing supplies category restriction.'},
 capacity32=dict(ordinary_slots=[0,31],special_slots=[32,331],special_native_slots=[83,382]),
 recommendation='Persist/validate special positions separately under same container2; retain ordinary capacity32 and original capacity packet. Accept audited FOOD23/CROP28 items into special cells, recover nonmatching special items back to normal through original atomic transfer/sort; do not open300 ordinary/task slots.',
 unresolved=['Localized Chinese panel title was not recovered here; ToolBag is its exact internal name.',
             'Official server implementation is absent; category-specific source/destination checks must be explicit in reconstruction.',
             'Other special item categories/containers are outside the two-way original FOOD/CROP callback evidence.'])
(HERE/'tool_bag_partition_audit_1101.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'catalog_counts':{k:r['count_in_captured_catalog'] for k,r in rows.items()},
 'ui_string_evidence':[line for line in native.splitlines() if any(v in line for v in ('toolBag','ShowToolBag','SetBagGrid','TOOL_BAG'))]},ensure_ascii=False,indent=2))
