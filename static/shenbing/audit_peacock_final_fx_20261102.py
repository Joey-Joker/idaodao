"""Offline audit of original Shenbing13 level16 FX metadata; no live APIs."""
from pathlib import Path
import hashlib,json,sys
HERE=Path(__file__).resolve().parent
CORE=HERE.parents[1]
sys.path.insert(0,str(CORE/'static'))
import current_listen_static as native

def source(path):
    raw=(CORE/path).read_bytes()
    return dict(path=path,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())

def code(start,end,claim):
    raw=native.rd(start,end-start)
    if len(raw)!=end-start:raise ValueError('missing retained native span')
    return dict(start=hex(start),end=hex(end),sha256=hashlib.sha256(raw).hexdigest(),raw_hex=raw.hex(),claim=claim,
        instructions=[dict(va=hex(i.address),bytes=i.bytes.hex(),op=i.mnemonic,args=i.op_str)
                      for i in native.MD.disasm(raw,start)])

def build():
    catalog=json.loads((HERE/'catalog.json').read_text(encoding='utf8'))
    levels=catalog['tables']['ShenbingLevelPttTable']
    rows=list(levels.values()) if isinstance(levels,dict) else levels
    assert len(rows)==780
    fx_rows=[r['m_nShenbingLevelId'] for r in rows if r['m_nFxItemId'] or r['m_bFxActive']]
    assert fx_rows==[1316]
    target=next(r for r in rows if r['m_nShenbingLevelId']==1316)
    assert (target['m_nShenbingId'],target['m_nShenbingLevel'],target['m_nRewardId'],target['m_nFxItemId'],target['m_bFxActive'],target['m_nBuffBehaviorId'])==(13,16,0,1088013,1,300067)
    assert target['m_nSkillIdArray']==[122501916]
    items=json.loads((CORE/'static/mall/item_catalog.json').read_text(encoding='utf8'))
    item=items['items']['1088013']
    assert item['kind']=='normal' and item['source_table']==0x230
    fashion=json.loads((CORE/'static/mall/fashion_resources/fashion_catalog.json').read_text(encoding='utf8'))
    assert '1088013' not in fashion['by_item']
    binding_rows=[];gift_rows=[];done=[]
    for ordinal,line in enumerate((CORE/'static/feature_resources/runtime_20261030_150404/items.jsonl').open(encoding='utf8-sig'),1):
        payload=json.loads(line).get('payload',{})
        for index,row in enumerate(payload.get('rows',[])):
            if row.get('id')==1088013:
                (binding_rows if payload.get('kind')=='gift_item_binding_rows' else gift_rows).append(dict(line=ordinal,index=index,row=row))
        if payload.get('kind')=='gift_resource_done':done.append(payload)
    assert len(binding_rows)==1 and binding_rows[0]['row']['binding']==2
    assert done==[dict(kind='gift_resource_done',count=21069,matched=12629,errors=0)] and not gift_rows
    sources=[source(p) for p in (
        'static/shenbing/catalog.json',
        'static/shenbing/Data.Table.Shenbing.ShenbingLevelPttTable0_1263967223.xml',
        'static/mall/item_catalog.json','static/mall/read_item_catalog.js',
        'static/feature_resources/runtime_20261029_160338/items.jsonl',
        'static/feature_resources/runtime_20261030_150404/items.jsonl',
        'static/items/read_gift_resources.js','static/gifts/GIFT_RESOURCE_AUDIT.txt',
        'static/mall/fashion_resources/fashion_catalog.json',
        'native_shenbing.py','native_shenbing_profile.py','native_fashion.py')]
    return dict(schema='retained-peacock-final-fx-audit-v1',read_only=True,
        evidence_type='Retained original code/resources; local Capstone decoding, not REA provider Evidence and not live observation.',
        sources=sources,binary=dict(exe=str(native.EXE_PATH),exe_sha256=hashlib.sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            dump=str(native.DUMP_PATH),dump_sha256=hashlib.sha256(native.DUMP).hexdigest()),
        exact_target=target,fx_row_ids_among_780=fx_rows,item=item,binding_capture=binding_rows[0],gift_scan_complete=done[0],
        wardrobe_mapping=None,
        original_anchors=[
            code(0x2c89f10,0x2c89f87,'Original UI scans levels1..16: CommonReward first item and FxItem when FxActive, both added to reward display IDs.'),
            code(0x2c89fa0,0x2c89ff1,'Reward item IDs and FX item IDs merged into at most2 presentation entries; no inventory ownership mutation here.'),
            code(0x2c8bcd0,0x2c8bcfe,'C6 success manager scans first level1..16 with FxActive; stores the threshold level.'),
            code(0x2c8be86,0x2c8bece,'When acknowledged level equals FX threshold, original emits UI_STR_SHEN_BING_EQUIP_FX_ACTIVE_NOTICE using Shenbing display name.'),
            code(0x2c94da0,0x2c94e18,'The advanced17..32 UI path independently treats FxItem/FxActive as displayed reward metadata.'),
            code(0x2c94e91,0x2c94eb4,'Advanced reward metadata is assigned to Flash rewards member.'),
            code(0x2c906e1,0x2c90704,'Original max-level helper reads BuffBehavior separately and requires current level>=max; worker auditing this behavior owns effect semantics.')],
        established=[
            'Row1316 reward is0. CommonReward41013 belongs to Shenbing1 level16 (row116), not this transition.',
            '1088013 is the original normal-item template named 甲子·孔雀翎·终, stack1, binding enum2 BIND_GET. Decimal560 is manager offset0x230, not an independent item type560.',
            'The complete original gift reader scan has errors0 and no gift_item_rows record for1088013. Under the retained reader predicate this entails empty OtherEffect, empty nUseRewardArray and zero GiftDropCtrl/RewardID. This does not entail zero OtherClientEffect/dwSkillEffect/extra effect.',
            'FxActive is directly consumed by original upgrade UI reward display and exact-level effect activation notice. Neither recovered block grants a bag item or invokes wardrobe ownership.',
            'Only row1316 among all780 original level rows has nonzero FxItem/FxActive; an exact-row adapter can reject every other unimplemented effect instead of removing the global guard.',
            'Existing wardrobe catalog has no by_item mapping for1088013. Current compose_profile implements original granted skill effects but contains no FX-item/wardrobe ownership route. Current transaction deliberately rejects these unimplemented effects before cost.'],
        unknowns=[
            'Full item1088013 use fields, description, OtherClientEffect, dwSkillEffect and extra effect type/param have not been retained; compact item catalog and binding scan do not recover them.',
            'Original server handling of FxItem/FxActive is absent. UI reward display plus BIND_GET do not prove a physical item should be delivered, automatically consumed, or persisted as a fashion collection.',
            'The original C6 consumer is frontend acknowledgement/notice, not server transaction implementation. It cannot prove original ownership schema or permanent lifetime.',
            'BuffBehavior300067 semantics and required runtime replay belong to the separate behavior audit.'],
        integration_recommendations=[
            'Do not add1088013 to fashion_owned: it is not a FashionID and no original mapping exists.',
            'Do not call CommonReward41013 for row1316 or grant an additional item from a display-only metadata inference.',
            'Use an exact row1316/source-SHA effect adapter, leaving unrelated unsupported flags rejected. Keep original raw catalog immutable.',
            'If the behavior audit proves the permanent cosmetic is level-derived, derive its desired ownership/activation from authoritative Shenbing13>=16; compute profile and visual-state proposal before the single store commit with fees/materials/progress/history. Replay desired cosmetic state on login and role selection from saved level, not a second reward delivery.',
            'If original item use fields later prove a consumable ownership item, deliver only through the existing atomic reward machinery with original BIND_GET and explicit capacity/idempotency policy; do not also grant a second ownership reward.',
            'Regression targets: target15->16 exact original costs, forced persistence failure leaves materials/progress/FX/profile unchanged, duplicate same-session request does not charge/grant twice, relog derives same effect once, role switch never carries cosmetic across actors.'])

def main():
    data=build()
    out=HERE/'PEACOCK_FINAL_FX_AUDIT_20261102.json'
    out.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    text=['Peacock Shenbing13 level16 FX audit; read-only retained evidence.','']
    for key in ('established','unknowns','integration_recommendations'):
        text.append(key+':');text.extend(' - '+v for v in data[key]);text.append('')
    out.with_suffix('.txt').write_text('\n'.join(text),encoding='utf8')
    print(json.dumps(dict(path=str(out),sha256=hashlib.sha256(out.read_bytes()).hexdigest(),anchors=len(data['original_anchors'])),ensure_ascii=False))

if __name__=='__main__':main()
