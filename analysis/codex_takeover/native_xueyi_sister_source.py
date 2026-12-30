"""New original sister template/58D evidence; no entity or gameplay authority.

Pure candidate packet building only. The caller must own a real authenticated
NPC lifecycle/RID/scope/terrain transaction. This module never allocates an
actor, sends bytes, writes memory/Store or claims native render was tested.
"""
from functools import lru_cache
from pathlib import Path
import copy,hashlib,struct,xml.etree.ElementTree as ET
from npc_protocol import NpcSpawn,build_npc_spawn,build_native_spawn_image

TEMPLATE=11113001
ORIGINAL_AVATAR=160032671
ROW_SHA256='17eaecca753dec2e5587b078a5abdd30ed2bd8c42448ac70d50de7c8fa4a4937'
TABLE_SHA256='6d7cdc0cefd30383ac21c450dc570feff58defef196b0d9aa224412bd047ad2d'
CONFIG_SHA256='a191d098e390687d31278e8e53ea22ccbf9e092f5b4b7067f18e334fac706c3b'
RAW_ROW_OFFSET=1875907200
NATIVE_OWNER_OFFSET=0x53d6
# Original decoder3AEF0A0 consumes38E8430 at cursor213 for the original
# 1349-byte fixture's7-byte name including NUL,optional HP absent.
FIXTURE_OWNER_WIRE_OFFSET=213
SOURCES=dict(property_lookup=0x4936dd0,flag_metadata=0x493be5f,
    property_flag_offset=0x1dd,factory=0x1cefa50,flag_read=0x1cefb01,
    sister_class_branch=0x1cf037d,constructor_slot=0x691cdd8,
    constructor_slot_set=0x66aea0,constructor=0x36cb210,allocation_size=0x3918,
    sister_init=0x36cb440,npc_enter_handler=0x1d14320,npc_enter_apply=0x1d0b070,
    owner_wire_encoder=0x3aee785,owner_wire_decoder=0x3aef0a0,
    owner_component_copy=0x1d0bbd8,owner_component_offset=0x1238,
    init_owner_read=0x36cb49c,npc_enter_encoder=0x3aee340,npc_enter_decoder=0x3aee950)


@lru_cache(maxsize=1)
def _row():
    raw=(Path(__file__).resolve().parent/'static/skill_semantics/xueyi_sister_original_row.xml').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=ROW_SHA256:raise ValueError('Original sister XML source changed')
    row=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp')).attrib
    required=dict(dwNpcID=str(TEMPLATE),dwNpcIDName='NPC_XY_MM',szName='雪衣妹妹',enumNpcType='ET_SISTER',
        m_bXYSisterNpc='TRUE',bIsPartner='TRUE',bIsFollow='TRUE',iAvatarID=str(ORIGINAL_AVATAR),
        iAvatarIDName='AVATAR_NPC_XY_Test',dwFightingAI='11113001',dwFightingAIName='AI_XueYi_MeiMei')
    if any(row.get(k)!=v for k,v in required.items()):raise ValueError('Original dedicated sister identity/flag changed')
    return dict(row)


def original_template():
    return dict(attributes=copy.deepcopy(_row()),sources=dict(SOURCES),row_sha256=ROW_SHA256,
        raw_row_offset=RAW_ROW_OFFSET,native_flag_is_property_not_actor=True,
        native_instance_created=False,native_render_verified=False)


def original_config():
    raw=(Path(__file__).resolve().parent/'static/skill_semantics/xueyi_sister_original_config.xml').read_bytes()
    if hashlib.sha256(raw).hexdigest()!=CONFIG_SHA256:raise ValueError('Original SisterCfgTable source changed')
    tree=ET.fromstring(raw.replace(b'[XlsProp]',b'XlsProp'))
    rows=[r for r in tree.iter('mSisterCfg')if r.get('iId')is not None]
    if len(rows)!=1 or rows[0].get('iNpcId')!=str(TEMPLATE):raise ValueError('Original sister config/template mapping changed')
    row=rows[0]
    return dict(attributes=dict(row.attrib),prime_inherit=[dict(r.attrib)for r in row.iter('mSisterPrimeAttrInheritCfg')if r.get('szAttrName')],
        common_inherit=[dict(r.attrib)for r in row.iter('mSisterCommonAttrInheritCfg')if r.get('szAttrName')],
        source_sha256=CONFIG_SHA256,source_offset=2290665236,
        inherit_ratio_unit_verified=False,native_instance_created=False)


def _check(npc,owner):
    _row()
    if type(npc)is not NpcSpawn or npc.template_id!=TEMPLATE:
        raise ValueError('Exact original NPC_XY_MM template required;no quest/other-career substitute')
    if type(owner)is not int or not 0<owner<2**64 or ((owner>>48)&15)!=1 or owner==npc.actor:
        raise ValueError('Separate actual player owner RID required')
    build_native_spawn_image(npc)


def build_candidate_native_image(npc,owner):
    """Original encoder INPUT layout,never send as a packet body."""
    _check(npc,owner);image=bytearray(build_native_spawn_image(npc))
    struct.pack_into('<Q',image,NATIVE_OWNER_OFFSET,owner);return bytes(image)


def build_candidate_spawn(npc,owner):
    """Pure original58D variant with its audited owner field populated.

    Retains uniontag0. Dedicated class choice comes from ORIGINAL TEMPLATE
    m_bXYSisterNpc,not a forged puppet union or a manual native flag write.
    Optional native appearance/state extensions remain explicitly untested.
    """
    _check(npc,owner);packet=build_npc_spawn(npc);body=bytearray(packet[12:])
    offset=FIXTURE_OWNER_WIRE_OFFSET+(len(npc.name.encode('utf8'))+1-7)+(8 if npc.hp is not None else 0)
    if body[offset:offset+8]!=bytes(8):raise ValueError('Original empty owner skeleton changed')
    struct.pack_into('>Q',body,offset,owner)
    return packet[:12]+bytes(body)
