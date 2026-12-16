"""Extract current native Knack table and preserve explicit child bindings."""
from pathlib import Path
import collections,hashlib,json,mmap,re,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[3]
SOURCE=ROOT/'analysis/server_build/out/tablebin_decomp.bin'
ENUM=['WUDANG','HUASHAN','BADAO','GAIBANG','TANGMEN','WUDU','SHAOLIN','BAIHUA','SHENDAO','YIHUA','CONGLONG','XUEYI','CHANGSHENG','WANXIANG']
NAMES=['真武','太白','神威','丐帮','唐门','五毒','少林','天香','神刀','移花','从龙','雪衣','长生','万象']

def main():
    raw=(HERE/'KnackCfgTable.xml').read_bytes()
    node=ET.fromstring(re.sub(rb'\[([A-Za-z0-9_]+)\]',rb'\1',raw))
    assert node.attrib['ObjName']=='Data.Table.Knack.KnackCfgTable'
    fields=collections.Counter();rows=[]
    for n in node.findall('./KnackCfgTable/mItems/mItems'):
        r=dict(n.attrib);fields.update(r.keys())
        for k,v in list(r.items()):
            if k=='bIsKnackPoint':r[k]={'TRUE':True,'FALSE':False}[v]
            elif k=='eCareer':r[k]=ENUM.index(v.removeprefix('AC_'))
            elif k.startswith('i') and k!='iSelectKnackIDGroup':r[k]=int(v)
        explicit=[int(x.attrib['v']) for x in n.findall('./iSelectKnackIDGroupArray/iSelectKnackIDGroupArray')]
        spelled=[int(v) for v in r['iSelectKnackIDGroup'].split(';') if v]
        assert explicit==spelled,(r['iKnackID'],explicit,spelled)
        r['iSelectKnackIDGroupArray']=explicit;rows.append(r)
    points=[r for r in rows if r['bIsKnackPoint']]
    by_id={r['iKnackID']:r for r in rows};assert len(by_id)==len(rows)
    referenced=set();careers=[]
    for c in range(14):
        selected=sorted([r for r in points if r['eCareer']==c],key=lambda r:r['iKnackPointPos'])
        assert [r['iKnackPointPos'] for r in selected]==list(range(6)),(c,len(selected))
        for r in selected:
            children=r['iSelectKnackIDGroupArray'];assert len(children)==3 and len(set(children))==3
            assert r['iDefaultSelectKnackID'] in children
            assert not r['iSkillDecoID']
            for child in children:
                item=by_id[child]
                assert not item['bIsKnackPoint'] and item['eCareer']==c and item['iSkillDecoID']>0
                assert item['iUnlockPosActorLevel']==r['iUnlockPosActorLevel']
                assert item['iSelectKnackIDGroupArray']==[0]
                assert child not in referenced;referenced.add(child)
        careers.append({'career':c,'enum':'AC_'+ENUM[c],'name':NAMES[c],'points':[r['iKnackID'] for r in selected]})
    leftovers=[r['iKnackID'] for r in rows if not r['bIsKnackPoint'] and r['iKnackID'] not in referenced]
    # Inventory other source symbols without assigning unproved semantics.
    resource_symbols=[]
    with SOURCE.open('rb') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mm:
        for term in (b'KnackDefault',b'KnackPlan',b'KnackCost',b'KnackComm',b'KnackRead',b'KnackUnlock',b'KnackCreate'):
            p=0;hits=[]
            while len(hits)<30:
                at=mm.find(term,p)
                if at<0:break
                p=at+len(term);hits.append({'offset':at,'context':mm[max(0,at-90):at+220].decode('utf-8','replace')})
            resource_symbols.append({'term':term.decode(),'hits':hits})
    lua_path=HERE/'support_Common_164461107.bin';lua=lua_path.read_bytes()
    matches=list(re.finditer(rb'Name\s*=\s*"([^"\r\n]+)"\s*,\s*KnackIDs\s*=\s*\{([\d\s,]+)\}',lua))
    assert len(matches)==42
    defaults=[]
    for career in range(14):
        plans=[]
        for index,m in enumerate(matches[career*3:career*3+3]):
            ids=[int(v) for v in re.findall(rb'\d+',m[2])];assert len(ids)==6
            for slot,kid in enumerate(ids):
                point=by_id[careers[career]['points'][slot]]
                assert kid in point['iSelectKnackIDGroupArray'] and by_id[kid]['eCareer']==career
            plans.append({'index':index,'name':m[1].decode(),'knack_ids':ids})
        assert [p['name'] for p in plans]==['话本配置','论剑配置','团战配置']
        defaults.append({'career':career,'plans':plans})
    sources=json.loads((HERE/'source_inventory.json').read_text())
    sources.append({'name':'QSConfig.SkillKnackCfg.Default','source':'SFC/Common.sfc','frame_offset':164461107,'length':len(lua),'sha256':hashlib.sha256(lua).hexdigest(),'file':lua_path.name})
    doc={'schema':'original-knack-resources','version':1,'sources':sources,'source_sha256':hashlib.sha256(raw).hexdigest(),'tables':{'KnackCfgTable':rows},'careers':careers,'default_plans':defaults,'audit':{'row_count':len(rows),'point_count':len(points),'option_count':len(referenced),'unreferenced_option_ids':leftovers,'field_counts':dict(fields),'resource_symbols':resource_symbols},'policy':['Explicit original table references only; no saved state or automatic choice.','Default IDs and Lua default plans are resource suggestions, not earned selections.','Selection eligibility validates career, slot, parent link and level; ownership/unlock and charges are caller responsibilities.','Skill decorators alter combat behavior; catalog bindings do not implement authoritative combat effects.','No currency mapping or automatic unlock cost inferred from absent fields.']}
    (HERE/'catalog.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'rows':len(rows),'points':len(points),'options':len(referenced),'unreferenced':leftovers,'careers':[{'career':c['career'],'points':c['points']} for c in careers],'fields':dict(fields),'symbols':resource_symbols},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
