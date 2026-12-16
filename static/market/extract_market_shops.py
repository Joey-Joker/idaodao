from pathlib import Path
import hashlib,json,xml.etree.ElementTree as ET
HERE=Path(__file__).resolve().parent
SOURCE=HERE.parent/'mall/Data_Table_ShopTable_ShopTable.xml'
rows=[dict(e.attrib) for e in ET.fromstring(SOURCE.read_bytes().replace(b'[XlsProp]',b'XlsProp')).iter('mShops') if 'dwShopID' in e.attrib]
by_id={int(r['dwShopID']):r for r in rows};by_name={r['dwShopIDName']:r for r in rows}
roots={int(r['dwShopID']) for r in rows if r.get('bInShopGroup')=='TRUE'}
pending=list(roots);wanted=set();children={}
while pending:
    sid=pending.pop()
    if sid in wanted:continue
    wanted.add(sid);row=by_id[sid]
    child=row.get('dwChildShopID')
    if child:
        target=by_name[child];cid=int(target['dwShopID']);children[str(sid)]=cid;pending.append(cid)
(HERE/'market_shop_ids.json').write_text(json.dumps(sorted(wanted),indent=2),encoding='utf-8')
doc={'source':str(SOURCE),'source_sha256':hashlib.sha256(SOURCE.read_bytes()).hexdigest(),
     'roots':sorted(roots),'shop_ids':sorted(wanted),'children':children,
     'shops':{str(s):by_id[s] for s in sorted(wanted)}}
(HERE/'market_shop_metadata.json').write_text(json.dumps(doc,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'count':len(wanted),'roots':len(roots),'shop_ids':sorted(wanted),'children':children}))
