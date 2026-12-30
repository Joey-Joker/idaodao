"""Hash-checked original map/event links for the audited huaben maps."""
import hashlib
from functools import lru_cache
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent/'static/dungeons/event_chain'
SUPPORTED={10898:13002,10899:13001,10906:11001,10924:13005,10940:13200,10352:13009,10353:13100,11305:14090}
SOURCES={
    'GenericSceneMapCfg_1824049530.xml':'d9798e326bfde3036ec6456c309c6630d09fd9c0f19313e0a3bbebc724ed6ade',
    'GenericSceneMapCfg_2322693467.xml':'f0a9af6e3e2743d6824d71149b3fdcc92ae06be588f147c832e1d6f57f0b3b24',
}

@lru_cache(maxsize=1)
def verified_links():
    for name,digest in SOURCES.items():
        raw=(ROOT/name).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=digest:raise ValueError('Original instance event source changed')
        root=ET.fromstring(raw)
        for map_id,event in SUPPORTED.items():
            matches=[n.findtext('logic_id') for n in root.findall('generic_sc_map') if n.findtext('map_id')==str(map_id)]
            if matches!=[str(event)]:raise ValueError('Original map/event link mismatch')
    return dict(SUPPORTED)

def logic_id(map_id):
    if type(map_id)is not int or map_id not in SUPPORTED:raise ValueError('Unaudited instance event map')
    return verified_links()[map_id]
