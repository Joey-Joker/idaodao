"""Offline original CLI/config/native character selection evidence. Never runs game."""
from pathlib import Path
import contextlib,hashlib,json,sys
CORE=Path(__file__).resolve().parents[2];HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(CORE/'static'))
import current_listen_static as n
SPANS=[(0x4CDFB0,0x3D),(0x69D1C0,8),(0x6AC8DA,14),(0x6AC99C,0x8B),
 (0x6AD35F,0xA0),(0x74CB74,0x38),(0x74CBF7,0x25),(0x74CC7D,0x13),
 (0x74D120,0x4F),(0x754CC8,0x55),(0x754E12,0x15),(0x755532,7),
 (0x2F3F4E2,0xAA),(0x1AD7589,0x32),(0x1AD763F,7),(0x265F500,0x65)]
def build():
 d={'schema':'original-native-character-auto-selection-v1','offline_static_only':True,
 'exe_sha256':hashlib.sha256(n.EXE_PATH.read_bytes()).hexdigest(),
 'saved_text_sha256':hashlib.sha256(n.DUMP).hexdigest(),
 'cli':{'AutoSelectCharacter_1':{'exact_literal':True,'global_value':-1,'effect':'disable native automatic character selection'},
 'AutoSelectCharacter0':{'exact_literal':True,'global_value':0,'effect':'force first character'},
 'AutoSelectCharacter2':{'supported_syntax_proven':False,'boundary':'The exact CLI comparison block has only _1 and0; next branch6AD3FF is openautomate. Do not assume arbitrary numeric suffix works.'},
 'global':'63EEDF8','original_pe_default':int.from_bytes(n.rd(0x63EEDF8,4),'little'),
 'global_default_meaning':'1 means defer to config, not select index1',
 'config_path_override':'-ServerCfg <path>;6AC9D3..6ACA22 consumes following token and assigns path6806DB0'},
 'config':{'default_path':'XYGameServer.fcf','default_initialization':'4CDFB6..4CDFE8',
 'provider_vtable':'534EC60;slot78=69D1C0 -> address6806DB0',
 'loader':'74CB00;74DD30 creates fcf/fcb candidates;available fcb preferred;otherwise74CC88 text FCF parser',
 'attribute_location':'root direct attribute;not CurrentSetting nested section',
 'key':'AutoSelectCharacter','value_parser':'74D120 -> format%d at535DFBC',
 'text_example':'AutoSelectCharacter = 2;\r\n',
 'text_syntax_evidence':'754E19 delimiter{}; at5364750;754CE6/755532 delimiter= at5364754;754C50 handles tokens;74D15A parses decimal integer',
 'live_default_file_resolved':False,
 'warning':'No loosefcf/fcb was found in bounded file-name inventory;default may be VFS-backed. This audit does not claim a new config was loaded or that a one-line replacement preserves all other required settings.'},
 'native_selection':{'index_base':0,'third_index':2,'native_entry':'2F3F562..2F3F56C ->1AD7540(index)',
 'bounds':'1AD7593..1AD75A0 clamps to0..count-1, count6423FE8',
 'row_stride':'0x1348','rid_array_base':'6423FEC','send_function':'265F4E0',
 'send':'265F510..535 RID=*(6423FEC+index*1348);265F55B opcode320,2C native struct ->1D4F150;then341',
 'caveat':'Original character movie branch may defer send;native flow and original client cache are retained. No synthetic320 is authorized by this evidence.'},
 'guards':[{'va':hex(a),'size':s,'bytes':n.rd(a,s).hex(),'sha256':hashlib.sha256(n.rd(a,s)).hexdigest()}for a,s in SPANS]}
 (HERE/'native_autoselect_proof.json').write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
 with(HERE/'native_autoselect_proof.txt').open('w',encoding='utf8')as out,contextlib.redirect_stdout(out):
  for a,s in SPANS:n.dis(a,s)
 return d
if __name__=='__main__':print(json.dumps(build()['config'],ensure_ascii=False))
