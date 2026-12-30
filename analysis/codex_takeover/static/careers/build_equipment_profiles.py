"""Build career equipment/appearance evidence from extracted shipped XML tables."""
from pathlib import Path
import json, re, xml.etree.ElementTree as ET

HERE=Path(__file__).resolve().parent
NAMES={0:'真武',1:'太白',2:'神威',3:'丐帮',4:'唐门',5:'五毒',6:'少林',7:'天香',8:'神刀',9:'移花',10:'从龙',11:'雪衣',12:'长生',13:'万象'}
NATIVE_IDS={'ZW':0,'TB':1,'SW':2,'GB':3,'TM':4,'WD':5,'SL':6,'TX':7,'SD':8,'YH':9,'CL':10,'XY':11,'CS':12,'WX':13}
def xml(name):
    text=(HERE/name).read_text(encoding='utf-8')
    text=re.sub(r'\[([^\]]+)\]',r'\1',text)
    return ET.fromstring(text)

def build():
    profiles={}
    equipment=json.loads((HERE.parent/'equipment/catalog.json').read_text(encoding='utf-8'))['items']
    for row in xml('PlayerAvatarCreateTable.xml').iter('mPlayerAvatarConfig'):
        if 'mJobID' not in row.attrib: continue
        cid=int(row.get('mJobID')); sex=int(row.get('mSex'))
        assert cid==NATIVE_IDS[row.get('mJobIDName')], row.attrib
        p=profiles.setdefault(str(cid),dict(id=cid,name=NAMES[cid],enum=row.get('mJobIDName'),appearances={},equipment=[]))
        p['appearances'][str(sex)]={'preview_npc_id':int(row.get('mJobNpcID')),'preview_looks':[int(x.get('mNpcID')) for x in row.iter('mNpcIDs') if x.get('mNpcID')]}
    compose={x.get('mAvatarCategoryIDName'):x for x in xml('PlayerAvatarComposeConfig.xml').iter('mPlayerAvatarConfigs') if x.get('mAvatarCategoryID')}
    for row in xml('PlayerAvatarComposeConfigTable.xml').iter('mPlayerAvatarConfig'):
        if 'mJobID' not in row.attrib: continue
        cid=row.get('mJobID'); sex=row.get('mSex'); aid=int(row.get('mAppearID'))
        a=profiles[cid]['appearances'].setdefault(sex,{})
        a.update(appearance_id=aid,appearance_name=row.get('mAppearIDName'))
        category=row.get('mAppearIDName').replace('APPEAR_PLAYER_','AVATAR_PLAYER_')
        if category in compose:
            c=compose[category]
            a.update(avatar_category_id=int(c.get('mAvatarCategoryID')),body_build=c.get('meBodyBuild'),animation_network=c.get('mNetworkName'),animation_set=int(c.get('mAnimSet','0')),avatar_category_name=category)
    for row in xml('StarterEquipmentConfig.xml').iter('m_Items'):
        if 'nCareer' not in row.attrib:continue
        symbol=row.get('nCareerName').removeprefix('EQUIP_')
        symbol={'HS':'TB','BD':'SW','Wdu':'WD'}.get(symbol,symbol)
        assert int(row.get('nCareer'))==NATIVE_IDS[symbol], row.attrib
        p=profiles[row.get('nCareer')]
        arrays={str(i):[int(x.get('v')) for x in row.findall(f'./dwBodyItemID{i}Array/dwBodyItemID{i}Array')] for i in (1,2,3)}
        p['starter_item_arrays']=arrays
        p['starter_item_symbols']=row.get('dwBodyItemID1').strip(';').split(';')
        p['equipment']=[]
        for tid in arrays['1']:
            item=equipment[str(tid)]
            position,=item['allowed_slots']
            p['equipment'].append(dict(template_id=tid,position=position,container=1,durability=item['durability']))
        p['newbie_skills']=[int(x.get('v')) for x in row.findall('./dwSkillIDArray/dwSkillIDArray')]
    profiles={str(cid):profiles[str(cid)] for cid in sorted(NAMES)}
    out={'sources':['StarterEquipmentConfig.xml (NewbieAwardTable)','PlayerAvatarCreateTable.xml','PlayerAvatarComposeConfigTable.xml','PlayerAvatarComposeConfig.xml','../equipment/catalog.json (original Equipment slots and durability)'],
         'notes':['Equipment IDs are exact shipped NewbieAwardTable values, not formula-derived. Every starter item is retained; slots and durability come from its original Equipment row.','Appearance ID, avatar category ID and body-build numeric enum are distinct. Preserve captured native 2F8 full model; do not reuse SW bodytype or appearance for all careers.','Career names are human labels; enum is the exact shipped create-table symbol.','Tables declare stale ArrayCount values; all actual child records were parsed.'], 'profiles':profiles}
    (HERE/'equipment_profiles.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
    for p in profiles.values(): print(p['id'],p['name'],p['enum'],[x['template_id'] for x in p['equipment']],[(k,v.get('appearance_id'),v.get('body_build')) for k,v in p['appearances'].items()])
    return out
if __name__=='__main__':build()
