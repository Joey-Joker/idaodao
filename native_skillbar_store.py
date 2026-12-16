"""Role-owned native remote config; independent of the unrelated409 array.

33F already contains all three typed shortcut bars and native keybindings.
Persist that exact payload atomically.343 restores it, retaining the current
login trailer. An empty user layout is a real layout, never a default request.
"""
import copy,json,math,os,struct,tempfile,time
from pathlib import Path
from skillbar_protocol import decode_config_payload,build_config_payload
from skill_protocol import request_body,response

SCHEMA='tianya-offline-skillbar';VERSION=1;MAX_BYTES=65536
SETTINGS_SIZE=0xe10

class SkillbarError(ValueError):pass

def default_response(template,default_main=None):
    current=decode_config_payload(template[12:]);bars=copy.deepcopy(current['bars'])
    if default_main is not None:
        if len(default_main)>30:raise SkillbarError('Default shortcut count')
        bars=[(1,[(sid,3) for sid in default_main]+[(0,0)]*(30-len(default_main))),(1,[(0,0)]*30),(1,[(0,0)]*30)]
    return response(0x343,build_config_payload(current['global_keys'],bars,current['trailer']))

class SkillbarStore:
    def __init__(self,root,actor,career=None):
        if type(actor) is not int or not 0<actor<2**64:raise SkillbarError('Invalid shortcut owner')
        if career is not None and (type(career) is not int or not 0<=career<=255):raise SkillbarError('Invalid shortcut career')
        self.root=Path(root);self.actor=actor;self.career=career
        self.path=self.root/f'role_skillbar_{actor}.json'
        self.settings_path=self.root/f'role_client_settings_{actor}.bin'

    def _payload(self,value):
        if type(value) is not bytes or len(value)>6000:raise SkillbarError('Native shortcut payload bound')
        try:decode_config_payload(value)
        except (ValueError,TypeError) as error:raise SkillbarError(str(error)) from error
        return value

    def load(self):
        if not self.path.exists():return None
        if self.path.stat().st_size>MAX_BYTES:raise SkillbarError('Shortcut save too large')
        try:data=json.loads(self.path.read_text(encoding='utf8'))
        except (ValueError,UnicodeError) as error:raise SkillbarError('Unreadable shortcut save') from error
        if (type(data) is not dict or set(data)!={'schema','version','actor','career','payload_hex','updated'} or
                data['schema']!=SCHEMA or type(data['version']) is not int or data['version']!=VERSION or type(data['actor']) is not int or data['actor']!=self.actor or
                type(data['career']) is not type(self.career) or data['career']!=self.career or
                type(data['updated']) not in (int,float) or not math.isfinite(data['updated']) or
                type(data['payload_hex']) is not str or len(data['payload_hex'])>12000):
            raise SkillbarError('Shortcut save owner/schema mismatch')
        try:payload=bytes.fromhex(data['payload_hex'])
        except ValueError as error:raise SkillbarError('Shortcut payload encoding') from error
        return self._payload(payload)

    def save(self,payload):
        payload=self._payload(payload)
        data=dict(schema=SCHEMA,version=VERSION,actor=self.actor,career=self.career,payload_hex=payload.hex(),updated=time.time())
        raw=json.dumps(data,ensure_ascii=False,indent=2).encode('utf8')
        if len(raw)>MAX_BYTES:raise SkillbarError('Shortcut save capacity')
        self._replace(self.path,raw)

    def _replace(self,path,raw):
        fd,name=tempfile.mkstemp(prefix=path.name+'.',suffix='.tmp',dir=self.root)
        try:
            with os.fdopen(fd,'wb') as stream:stream.write(raw);stream.flush();os.fsync(stream.fileno())
            os.replace(name,path)
        finally:
            if os.path.exists(name):os.unlink(name)

    def save_request(self,inner):
        payload=request_body(0x33f,inner)
        if int.from_bytes(inner[16:24],'big')!=self.actor:raise SkillbarError('Foreign shortcut request')
        self.save(payload)
        return decode_config_payload(payload)

    def save_settings_request(self,inner):
        payload=request_body(0x355,inner)
        if int.from_bytes(inner[16:24],'big')!=self.actor:
            raise SkillbarError('Foreign client settings request')
        if (len(payload)!=SETTINGS_SIZE+12 or int.from_bytes(payload[:4],'big')!=SETTINGS_SIZE
            or payload[4:8]!=b'\x02\0\0\0'):
            raise SkillbarError('Invalid original version-2 client settings')
        self._replace(self.settings_path,payload[4:-8])

    def restore_settings(self,template):
        if (len(template)<24 or struct.unpack_from('>III',template)!=(len(template),0x349,0x349)
            or int.from_bytes(template[12:16],'big')!=len(template)-24):
            raise SkillbarError('Invalid original client settings template')
        try:
            with self.settings_path.open('rb') as stream:blob=stream.read(SETTINGS_SIZE+1)
        except FileNotFoundError:
            return template
        if len(blob)!=SETTINGS_SIZE or blob[:4]!=b'\x02\0\0\0':
            raise SkillbarError('Invalid saved client settings')
        return response(0x349,struct.pack('>I',len(blob))+blob+template[-8:])

    def _legacy_main(self):
        # The old handler saved only409's main-skill array. Use it only as a
        # one-time fallback when no complete remote config has ever been saved.
        path=self.root/(f'role_skill_slots_{self.actor}.json' if self.actor!=0x10000034fa031 else 'offline_skill_slots.json')
        if not path.exists():return None
        if path.stat().st_size>MAX_BYTES:raise SkillbarError('Legacy shortcut save too large')
        try:data=json.loads(path.read_text(encoding='utf8'));slots=data['slots']
        except (ValueError,KeyError,TypeError) as error:raise SkillbarError('Invalid legacy shortcuts') from error
        if (data.get('actor')!=self.actor or type(slots) is not list or len(slots)!=30 or
                any(type(s) is not int or not 0<=s<2**31 for s in slots)):
            raise SkillbarError('Legacy shortcut owner/schema mismatch')
        return [(s,3) if s else (0,0) for s in slots]

    def restore(self,template,default_main=None):
        if type(template) is not bytes or len(template)<12 or struct.unpack_from('>III',template)!=(len(template),0x343,0x343):raise SkillbarError('Native343 template required')
        current=decode_config_payload(template[12:]);saved=self.load()
        if saved is not None:
            parsed=decode_config_payload(saved)
            payload=build_config_payload(parsed['global_keys'],parsed['bars'],current['trailer'])
            return response(0x343,payload),'saved'
        legacy=self._legacy_main();bars=copy.deepcopy(current['bars']);origin='captured'
        if legacy is not None:bars[0]=(1,legacy);origin='legacy'
        elif default_main is not None:
            if len(default_main)>30:raise SkillbarError('Default shortcut count')
            slots=[(sid,3) for sid in default_main]+[(0,0)]*(30-len(default_main))
            bars=[(1,slots),(1,[(0,0)]*30),(1,[(0,0)]*30)];origin='career_default'
        payload=build_config_payload(current['global_keys'],bars,current['trailer'])
        return response(0x343,payload),origin
