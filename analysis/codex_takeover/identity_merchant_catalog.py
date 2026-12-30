"""Read-only retained original merchant data; no missing market fabrication."""
from pathlib import Path
from fractions import Fraction
import hashlib,json,re,xml.etree.ElementTree as E

BASE=Path(__file__).resolve().parent/'static/identity'
SOURCE_SHAS=(
 '60cdd6db24ed21aa812b9fb8b6afd130319f66fa4a5ba1d902d96939e35cedeb',
 '8a8f43e8b6465c45029c9981f6c6545b9ba05c2441750e0df7ca382746c9f4fc')
GOODS=('米','盐','布')
# Zero-based original market enums; these are not map IDs.
CITIES=('开封','杭州','江南')
CITY_MAPS=(10012,10010,10011)

class MerchantCatalog:
    def __init__(self):
        manifest=json.loads((BASE/'merchant_basic_sources.json').read_text('utf8'))
        if len(manifest)!=2:raise ValueError('merchant original source count')
        variants=[]
        for record,expected in zip(manifest,SOURCE_SHAS):
            path=BASE/record['file'];raw=path.read_bytes()
            if record['sha256']!=expected or hashlib.sha256(raw).hexdigest()!=expected:
                raise ValueError('merchant original source SHA')
            root=E.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',raw))
            rows=[dict(e.attrib)for e in root.iter('m_items')if e.get('id')]
            if rows!=record['rows']or len(rows)!=1:raise ValueError('merchant original source rows')
            variants.append(rows[0])
        shared={k:v for k,v in variants[0].items()if k!='money_to_extra_reward_item_price_min'}
        if shared!={k:v for k,v in variants[1].items()if k!='money_to_extra_reward_item_price_min'}:
            raise ValueError('merchant original snapshot conflict beyond documented minimum')
        self.original=shared
        self.extra_minimums=tuple(int(v['money_to_extra_reward_item_price_min'])for v in variants)
        self.prices=tuple(map(int,shared['sys_sell_price'].split(';')))
        if len(self.prices)!=9:raise ValueError('merchant original nine prices')
        self.buy_price=int(shared['sys_buy_price'])
        self.minimum_allocation=int(shared['sys_sell_item_num_min'])
        placement=json.loads((BASE/'merchant_routes_ui_sources.json').read_text('utf8'))['placements']
        self.brokers={}
        for row in placement:
            p=row['point']
            if p['TypeId']!='168003':continue
            map_id=row['map_id']
            if map_id in self.brokers:raise ValueError('merchant ambiguous original broker')
            self.brokers[map_id]=dict(template_id=168003,map_id=map_id,instance_id=int(p['InstanceID']),
                x=int(p['PosX']),y=int(p['PosY']),source_z=int(p['PosZ']),direction=int(p['Direction']),
                source_sha256=row['source']['sha256'])
        if set(self.brokers)!={10010,10012}:raise ValueError('merchant original two broker domains')

def original_dynamic_gongli(server_top_average):
    """Exact original Lua arithmetic as Fraction, with a required real input.

    A caller without server aggregate data must declare its separate offline
    substitute. This helper never invents a server ranking or silently floors.
    """
    value=server_top_average
    if type(value)is not int or value<0:raise ValueError('merchant trusted top average required')
    if value<20000:return Fraction(18000)
    if value<27181:return Fraction(value*9,10)
    if value<43000:return Fraction((value-23000)*35,100)+23000
    if value<44100:return Fraction(30000)
    if value<97295:return Fraction((value+12300)*75,100)-12300
    return Fraction((value-39000)*53,100)+39000

_CATALOG=None
def catalog():
    global _CATALOG
    if _CATALOG is None:_CATALOG=MerchantCatalog()
    return _CATALOG
