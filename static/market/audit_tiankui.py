from pathlib import Path
import contextlib,io,json,struct,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
import current_listen_static as s
out=io.StringIO()
with contextlib.redirect_stdout(out):
    cost_switch=0x32e61a0+(19-1)*4
    target=0x400000+struct.unpack('<I',s.rd(cost_switch,4))[0]
    print('ShopCostResType19 jump slot',hex(cost_switch),'->',hex(target))
    s.dis(target,45)
    label_switch=0x1e47210+9*4
    target=0x400000+struct.unpack('<I',s.rd(label_switch,4))[0]
    print('MoneyIndex9 label jump slot',hex(label_switch),'->',hex(target))
    s.dis(target,33)
(HERE/'tiankui_money_static_evidence.txt').write_text(out.getvalue(),encoding='utf-8')
doc=json.loads((HERE/'market_catalog.json').read_text(encoding='utf-8'))
rows=[]
for sid in doc['shops']['4063']['shelf_ids']:
    shelf=doc['shelves'][str(sid)];src=shelf['source']
    rows.append(dict(shelf_id=sid,item_id=shelf['item_id'],name=shelf['item_name'],price=shelf['costs'][0]['cost_param1'],
        **{k:src[k] for k in ('buy_condition','show_condition','limited','personal_limit','personal_inventory_max','refresh_mode','refresh_parameter')}))
result={'shop_id':4063,'money_cost_type':19,'native_money_index':9,'label':'QS_MONEY_TIANKUIBI',
        'money_component_offset':'0x58','mapping_evidence':'tiankui_money_static_evidence.txt','rows':rows}
(HERE/'tiankui_catalog_audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
print(out.getvalue());print('Saved14rows',len(rows))
