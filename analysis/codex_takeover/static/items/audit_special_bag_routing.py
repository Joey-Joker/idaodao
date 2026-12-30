"""Reproduce the saved-native FOOD/CROP bag partition audit; no runtime access."""
from pathlib import Path
import contextlib,hashlib,io,json,os,struct,sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent))
import current_listen_static as native

def main():
    manifest_path=ROOT/'items_candidate.manifest.json'
    manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
    resource_path=Path(manifest['resource_source'])
    actual_hash=hashlib.sha256(resource_path.read_bytes()).hexdigest()
    assert actual_hash==manifest['resource_sha256']
    rows={row['id']:row for row in manifest['resources']}
    assert rows[2220250]['extParamType']==23 and rows[2002018]['extParamType']==0
    callback_first=struct.unpack('<Q',native.rd(0x56e9038+0x10,8))[0]
    callback_second=struct.unpack('<Q',native.rd(0x56e9000+0x10,8))[0]
    assert callback_first==0x310efb0 and callback_second==0x310efc0
    text=io.StringIO()
    with contextlib.redirect_stdout(text):
        for start,size in [(0x30f3e50,0x5e),(0x310efb0,0x42),
                           (0x30f3eb0,0x3e9),(0x1e751f0,0x416),
                           (0x3689f30,0x45),(0x4b518d8,0x71),
                           (0x4b5d417,0x27),(0x4b5d4da,0x27),
                           (0x3770460,0x9e)]:
            native.dis(start,size)
    report={
        'status':'STATIC_ROOT_CAUSE_WITH_MATCHING_ORIGINAL_RESOURCE',
        'field':{'name':'nExtParamType','offset':0x284,'reflection':'0x4b51905'},
        'special_types':{'23':'ITEM_EXT_KIND_FOOD','28':'ITEM_EXT_KIND_PLANT_CROP'},
        'container':2,'ordinary_slots':'[0,capacity)',
        'special_slots':'[capacity,capacity+300)',
        'native_mapping':'combinedIndex=networkPosition+51',
        'forward':{
            'function':'0x30f3eb0','invoke':'0x310efb0','scheduled_seconds':0.1,
            'callback_vtable':'0x56e9038',
            'empty_destinations':'UI[capacity..capacity+300), emptyFlag38!=0',
            'sources':'UI[0..capacity), emptyFlag38==0 and nativeBag[pos+51] resolves item',
            'qualification':'item.resource.nExtParamType in {23,28}',
            'wire':'action5/container2/mergeCount0/swapCountN:source=normalSlot,destination=extraSlot',
            'evidence':{'type23':'0x30f40e3','type28':'0x30f40ef->0x3689f30',
                        'temp_normal':'0x30f4118','temp_extra':'0x30f4135',
                        'wire_destination':'0x30f4217','wire_source':'0x30f421f','send':'0x30f424f'}},
        'reverse':{
            'function':'0x1e751f0','invoke':'0x310efc0','scheduled_seconds':0.3,
            'callback_vtable':'0x56e9000',
            'empty_destinations':'UI[0..capacity), emptyFlag38!=0',
            'sources':'UI[capacity..capacity+300), emptyFlag38==0 and nativeBag[pos+51] resolves item',
            'qualification':'item.resource.nExtParamType not in {23,28}',
            'wire':'source=extraSlot,destination=normalSlot'},
        'actual_case':{'capacity':32,'source':0,'source_template':2220250,
                      'source_name':rows[2220250]['name'],'source_ext_param_type':23,
                      'first_empty_special_destination':32,
                      'predicted_swap':{'source_slot':0,'destination_slot':32},
                      'explanation':'Normal food belongs in special partition; strict ordinary-only validation rejects it, so initialization repeats the same request.'},
        'excluded_hypotheses':['persistent current ghost83','expiry/status predicate in3689f30',
                               'astSwap amount/count reinterpretation','native missing-item sentinel returned as item',
                               'capacity off-by-one required to explain0->32'],
        'resource_evidence':{'manifest':str(manifest_path),'manifest_sha256':hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
                             'source':str(resource_path),'source_sha256':actual_hash,
                             'items':[{k:rows[x].get(k) for k in ('id','name','extParamType','typeParam','packMax')} for x in (2220250,2002018)]},
        'limits':['No production save/wire/capacity change performed.',
                  'Need explicit special partition persistence and transaction validation; do not treat all300 cells as ordinary capacity.',
                  'Prepared hook was not executed by this audit and must remain disabled after parent-reported attach crash.']}
    for filename,data in [('special_bag_routing_native.txt',text.getvalue()),
                          ('special_bag_routing_audit.json',json.dumps(report,ensure_ascii=False,indent=2))]:
        target=HERE/filename;temporary=target.with_suffix(target.suffix+'.tmp')
        temporary.write_text(data,encoding='utf-8');os.replace(temporary,target)
    print(json.dumps({'source_hash_verified':True,'normal0_template':2220250,
                     'classification':'FOOD23','predicted_native_swap':[0,32],
                     'forward_callback':hex(callback_first),'reverse_callback':hex(callback_second)},ensure_ascii=False))

if __name__=='__main__':main()
