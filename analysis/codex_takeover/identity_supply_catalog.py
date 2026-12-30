"""Extend existing personal shops only by exact current shelf/shop bindings."""
import copy,hashlib,json,xml.etree.ElementTree as ET
from functools import lru_cache
from pathlib import Path
HERE=Path(__file__).resolve().parent
SOURCE='static/identity/activity_resources_20261101_101219.json'
SHA='6b1c946f61eff07b7cf6eb18cba7652a1da17480c376e2e5ce05fa8333579e05'

@lru_cache(maxsize=1)
def _original():
 raw=(HERE/SOURCE).read_bytes()
 if hashlib.sha256(raw).hexdigest()!=SHA:raise ValueError('original identity supply source changed')
 d=json.loads(raw)
 if not d.get('read_only')or d.get('method')!='ReadProcessMemory':raise ValueError('identity supply original provenance')
 snap=d['snapshot']['identity_supplies']
 if snap['schema']!='original-identity-supply-shelves-rpm-v1'or snap['stride']!=0x2a0:raise ValueError('original supply schema')
 path=HERE/'static/mall/Data_Table_ShopTable_ShopTable.xml'
 root=ET.fromstring(path.read_bytes().replace(b'[XlsProp]',b'XlsProp'))
 shops={int(r.attrib['dwShopID']):dict(r.attrib)for r in root.iter('mShops')if 'dwShopID'in r.attrib}
 for row in snap['rows']:
  if hashlib.sha256(bytes.fromhex(row['raw'])).hexdigest()!=row['raw_sha256']:raise ValueError('original supply row SHA')
 return snap,shops

def merge_personal_shops(existing):
 snap,metadata=_original();out=dict(existing,shops=copy.deepcopy(existing['shops']),shelves=dict(existing['shelves']))
 from native_mall_catalog import MallCatalog
 from identity_tools import rows
 items=MallCatalog().items;tools=rows();added=[]
 for entry in snap['rows']:
  r=entry['source'];tid=r['item_id'];tool=tools.get(tid);normal=items.get(str(tid))
  if not tool and not normal:continue
  eligible=[sid for sid in r['shop_ids']if sid in metadata and metadata[sid].get('bCarryOn')=='SHOP_CARRY_ON_TYPE_PERSON'
            and metadata[sid].get('eShopRefreshType','SRT_NORMAL')=='SRT_NORMAL']
  if not eligible:continue
  key=str(r['shelf_id'])
  row=dict(shelf_id=r['shelf_id'],item_id=tid,item_name=tool['name']if tool else normal['name'],
   item_kind='equipment'if tool else normal['kind'],quantity_per_unit=r['pack_num'],shop_ids=list(r['shop_ids']),
   costs=copy.deepcopy(r['costs']),condition_blockers=[k for k in('show_condition','buy_condition','time_limit_condition','confirm_condition')if r[k]not in('',0)],source=copy.deepcopy(r))
  if key in out['shelves']:
   old=out['shelves'][key]
   if old['item_id']!=tid or old['costs']!=row['costs']:raise ValueError('current supply shelf conflicts with saved catalog')
  else:out['shelves'][key]=row;added.append(r['shelf_id'])
  for sid in eligible:
   shop=out['shops'].setdefault(str(sid),dict(shop_id=sid,attributes=metadata[sid],shelf_ids=[]))
   if r['shelf_id']not in shop['shelf_ids']:shop['shelf_ids'].append(r['shelf_id'])
 out['identity_supply_provenance']=dict(path=SOURCE,sha256=SHA,added_shelves=sorted(added),policy='original-personal-normal-shop-bindings-only')
 return out
