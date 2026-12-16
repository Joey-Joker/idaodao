"""Original PetTable provenance and explicit quality/default fields."""
import copy,hashlib,re,xml.etree.ElementTree as ET
from pathlib import Path
from functools import lru_cache
HERE=Path(__file__).resolve().parent
SOURCE_SHA='a22e6613f6c5cb7ae2867dd9188a2b0b49c2705c5cfe3e21d6a6daadf2623ea2'

@lru_cache(maxsize=1)
def catalog():
    path=HERE/'static/identity/hunting_pet_table_2326834306.xml';blob=path.read_bytes()
    if hashlib.sha256(blob).hexdigest()!=SOURCE_SHA:raise ValueError('original PetTable SHA changed')
    root=ET.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',blob));rows={}
    for node in root.iter('mPetProperty'):
        if 'dwPetID'not in node.attrib:continue
        r=dict(node.attrib);pid=int(r['dwPetID'])
        if pid in rows or r['eQuality']not in('PQ_NORMAL','PQ_RARE'):raise ValueError('original PetTable ID/quality')
        rows[pid]=dict(original=r,arrays={name:[int(x.attrib['v'])for x in node.findall(name+'/'+name)]for name in
            ('mNaturalSkillArray','mCommSkillArray','mCommSkillWeightArray','mCommSkillMaxLvArray','mSpecSkillWeightArray','mSpecSkillMaxLvArray')},
            source_sha256=SOURCE_SHA)
    if len(rows)!=125:raise ValueError('original PetTable125 coverage')
    return rows

def row(pet_id):
    try:return copy.deepcopy(catalog()[pet_id])
    except KeyError:raise ValueError('original pet resource absent')from None

def is_ordinary_animal(animal):
    try:return row(int(animal['nPetId']))['original']['eQuality']=='PQ_NORMAL'
    except(KeyError,ValueError):return False

@lru_cache(maxsize=1)
def skills():
    path=HERE/'static/identity/hunting_pet_table_25500393.xml';blob=path.read_bytes()
    if hashlib.sha256(blob).hexdigest()!='b21315676b70b8a116ca849b6e9bd5bb5fd090419a800ae6cfea2ce93c6b1070':raise ValueError('original PetSkillTable SHA changed')
    root=ET.fromstring(re.sub(rb'\s+\[[^\]]+\]="[^"]*"',b'',blob))
    return {int(x.attrib['iSkillID']):dict(x.attrib)for x in root.iter('m_vecPetSkills')if'iSkillID'in x.attrib}

@lru_cache(maxsize=1)
def _capacity_rows():
    import json
    rows=json.loads((HERE/'static/attr_level_rows.json').read_text('utf8'))
    enums=json.loads((HERE/'static/careers/career_skill_profiles.json').read_text('utf8'))['careers']
    lookup={r['career_id']:r['enum']for r in enums}
    return {(cid,int(r['level'])):int(r['pet_num_max'])for cid,enum in lookup.items()for r in rows if r['career']==enum}

def capacity(role,core,identity_catalog=None):
    """Original level pet_num_max plus audited ITAE_PET_COUNT additive effect."""
    from identity_catalog import IdentityCatalog
    try:base=_capacity_rows()[(role['career'],role['level'])]
    except KeyError:raise ValueError('original pet level capacity missing')from None
    identity_catalog=IdentityCatalog() if identity_catalog is None else identity_catalog
    extra=identity_catalog.attributes(core['identities'])[32]
    if not 1<=base+extra<=200:raise ValueError('original pet capacity native bounds')
    return base+extra
