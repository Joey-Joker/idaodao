"""核对此前根SFC索引之外的021JY原场景缓存；不将静态场景当作玩家方案。"""
from collections import Counter
from compression import zstd
from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from static.mall.decode_common_reward_ptt_20261112 import path_hash
from static.mall.inspect_villa_entity_create_transform_20261130 import function_evidence, native
from static.mall.inspect_villa_building_resource_boundary_20261201 import window
import housing_villa_catalog as catalog


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[4]
    archive = root/'Cache/data/world/level_021jy/level_021jy.sfc'
    labels, references = Counter(), Counter()
    hits, identities, positive, managers = [], [], [], []
    verified_names = 0
    total_decoded = 0
    with archive.open('rb') as stream:
        header = stream.read(12)
        if header[:4] != b'SFC\x1a' or struct.unpack_from('<I', header, 4)[0] != 4:
            raise ValueError('原021JY场景缓存不是已核对的V4索引')
        count, = struct.unpack_from('<I', header, 8)
        index = stream.read(count*12)
        if len(index) != count*12:
            raise ValueError('021JY缓存索引截断')
        entries = list(struct.iter_unpack('<QI', index))
        if len({key for key, _ in entries}) != count:
            raise ValueError('021JY缓存路径键重复')
        for ordinal, (key, offset) in enumerate(entries):
            if not 12+len(index) <= offset <= archive.stat().st_size-4:
                raise ValueError('021JY缓存成员偏移越界')
            stream.seek(offset)
            packed = stream.read(struct.unpack('<I', stream.read(4))[0])
            raw = zstd.decompress(packed)
            total_decoded += len(raw)
            size = raw[0] if raw else 0
            label = raw[1:1+size].decode('ascii') if 1 <= size <= 80 and raw[1:1+size].isascii() else '(other)'
            labels[label] += 1
            if label in ('QSDynamicHouseMgr', 'QSDynamicLayoutMgr', 'QSDynamicIslandMgr',
                         'QSDynamicSceneObjectMgr', 'QSLevelUnionMgr'):
                managers.append(dict(ordinal=ordinal, key=hex(key), offset=offset, root_class=label,
                    compressed_bytes=len(packed), compressed_sha256=sha256(packed).hexdigest(),
                    decoded_bytes=len(raw), decoded_sha256=sha256(raw).hexdigest(),
                    raw_hex=raw.hex()))
            layout_refs = sorted(set(match.group().decode('ascii') for match in re.finditer(
                rb'[dD][aA][tT][aA]\.[lL][aA][yY][oO][uU][tT]\.[A-Za-z0-9_.-]+', raw)))
            references.update(layout_refs)
            # GameObj的末次块保存本对象名；本次只解码已观察到的<=63字节ASCII短串。
            marker = raw.rfind(b'\x07GameObj\x02\x00')
            fullname = None
            if marker >= 0:
                at = marker+10
                if at < len(raw) and 0xC0 <= raw[at] <= 0xFF:
                    length = raw[at]-0xC0
                    name = raw[at+1:at+1+length]
                    if name.startswith(b'data.world.level_021JY.') and len(name) == length and name.isascii():
                        fullname = name.decode('ascii')
                        candidate = 'Cache/'+fullname.replace('.', '/')+'.bin'
                        if path_hash(candidate) != key:
                            raise ValueError(f'原GameObj名称与缓存路径哈希不符: {ordinal}')
                        verified_names += 1
                        if len(positive) < 4:
                            positive.append(dict(ordinal=ordinal, path=candidate, key=hex(key),
                                compressed_sha256=sha256(packed).hexdigest(), decoded_sha256=sha256(raw).hexdigest(),
                                decoded_bytes=len(raw), original_fullname=fullname, tail_hex=raw[-100:].hex()))
            matched = [term for term in ('411002', '411007', 'Home2', 'Villa', '517315',
                        'BuildingEntity', 'BluePrintRuntimeTable') if term.encode().lower() in raw.lower()]
            if matched:
                excerpts = []
                for term in matched:
                    found = raw.lower().find(term.encode().lower())
                    excerpts.append(dict(term=term, byte_offset=found,
                        context_hex=raw[max(0, found-48):found+len(term)+100].hex()))
                hits.append(dict(ordinal=ordinal, key=hex(key), offset=offset, root_class=label,
                    compressed_bytes=len(packed), compressed_sha256=sha256(packed).hexdigest(),
                    decoded_bytes=len(raw), decoded_sha256=sha256(raw).hexdigest(),
                    fullname=fullname, layout_references=layout_refs, matches=excerpts,
                    villa_only_village='Villa' in matched and b'villa' not in raw.lower().replace(b'village', b'')))
            identities.append((key, offset, len(packed), sha256(packed).hexdigest()))
    if count != 19433 or not positive:
        raise ValueError('原021JY缓存数量或GameObj路径阳性对照不符')
    related = []
    for filename, member in (('TableBin.sfc', 'Data/Table/Villa/VillaResTable.xml'),
                             ('Common.sfc', 'Data/Script/Logic/GamePlay/Villa/VillaMainConfig.lua')):
        path = root/'SFC'/filename
        with path.open('rb') as stream:
            head = stream.read(12)
            source_index = stream.read(struct.unpack_from('<I', head, 8)[0]*12)
            key = path_hash(member)
            ordinal, offset = next((i, at) for i, (hashed, at) in enumerate(
                struct.iter_unpack('<QI', source_index)) if hashed == key)
            stream.seek(offset)
            packed = stream.read(struct.unpack('<I', stream.read(4))[0])
        raw = zstd.decompress(packed)
        asset = dict(archive=str(path), member=member, ordinal=ordinal, offset=offset, key=hex(key),
            index_sha256=sha256(source_index).hexdigest(), compressed_bytes=len(packed),
            compressed_sha256=sha256(packed).hexdigest(), decoded_bytes=len(raw), decoded_sha256=sha256(raw).hexdigest())
        source = raw.decode('utf8-sig')
        if filename == 'TableBin.sfc':
            obj = ET.fromstring(source.replace('[XlsProp]', 'XlsProp'))
            rows = {int(row.attrib['iLandID']): row.attrib for row in obj.findall('./LandResTable/mLandRes/mLandRes')}
            if rows != catalog.lands():
                raise ValueError('原VillaResTable与已实现土地目录不一致')
            asset.update(root_children=[item.tag for item in obj], land_rows=len(rows),
                equals_current_catalog=True, surface_types=sorted({row['iSurfaceEntityID'] for row in rows.values()}),
                union_surface_types=sorted({row['iUnionSurfaceEntityID'] for row in rows.values()}))
        else:
            upload = re.search(r'VillaBluePrintTemplateUploadConfig\s*=\s*\{([^}]+)\}', source)
            if upload is None or 'function GetVillaBluePrintTemplateUploadConfig()' not in source:
                raise ValueError('原蓝图上传配置绑定变化')
            fields = re.findall(r'^\s*([A-Za-z][A-Za-z0-9_]*)\s*=', upload[1], re.M)
            if fields != ['uploadUrl']:
                raise ValueError('原蓝图上传配置字段变化')
            asset.update(upload_config_fields=fields, config_text_sha256=sha256(upload.group().encode()).hexdigest(),
                assessment='该配置仅提供蓝图上传服务地址，不包含本地默认模板实体清单；未访问该地址。')
        related.append(asset)
    pose_functions = [function_evidence(address) for address in (0x2E1D200, 0x2E1CDA0)]
    noise = window(0x2E1DA60, 0x2E1DB4B)
    asm = {row['address']: row['asm'] for item in pose_functions+[noise] for row in item['instructions']}
    checks = {
        '0x2e1d231': 'call 0x2e1b590',
        '0x2e1d24f': 'mov r9, rbx',
        '0x2e1d25c': 'call 0x140a300',
        '0x2e1d34d': 'mov r8, rdi',
        '0x2e1d356': 'call 0x2e1cda0',
        '0x2e1ced4': 'movups xmm9, xmmword ptr [rbx + 0x18]',
        '0x2e1cf28': 'call 0x40b06e4',
        '0x2e1cf65': 'call 0x2e1da60',
        '0x2e1cf75': 'addss xmm1, dword ptr [rbx + 0xc]',
        '0x2e1cf7f': 'addss xmm2, dword ptr [rbx + 0x10]',
        '0x2e1cf89': 'addss xmm0, dword ptr [rbx + 0x14]',
        '0x2e1cf93': 'movzx eax, byte ptr [rbx + 0x28]',
        '0x2e1cff3': 'call 0x1748400',
        '0x2e1da66': 'movabs rax, 0xcbf29ce484222325',
        '0x2e1da77': 'movabs rcx, 0x100000001b3',
        '0x2e1db29': 'imul eax, eax, 0x3e8',
    }
    for address, expected in checks.items():
        if asm[address] != expected:
            raise ValueError(f'原渲染姿态路径变化: {address}: {asm[address]}')
    constants = {hex(address): struct.unpack('<f', native.rd(address, 4))[0]
                 for address in (0x582FD38, 0x582FD98)}
    output = Path(__file__).with_name('villa_cached_world_contract_20261201.json')
    report = dict(schema='villa-cached-world-resource-probe-v1', as_of='2026-12-01',
        native_identity=dict(exe=str(native.EXE_PATH), exe_sha256=sha256(native.EXE_PATH.read_bytes()).hexdigest(),
            historical_dump=str(native.DUMP_PATH), historical_dump_sha256=sha256(native.DUMP).hexdigest(),
            historical_map=str(native.MAP_PATH), historical_map_sha256=sha256(native.MAP_PATH.read_bytes()).hexdigest()),
        scope=dict(offline_only=True, game_started=False, character_saves_modified=False,
                   archive_payload_scope='only the explicitly selected 021JY cached world archive; no other archive payloads scanned'),
        archive=dict(path=str(archive), bytes=archive.stat().st_size, sha256=sha256(archive.read_bytes()).hexdigest(),
            version=4, entries=count, index_sha256=sha256(index).hexdigest(), total_decoded_bytes=total_decoded,
            compressed_members_identity_sha256=sha256(json.dumps(identities, separators=(',', ':')).encode()).hexdigest()),
        root_classes=dict(labels), layout_references=dict(sorted(references.items())),
        gameobj_path_positive_controls=positive, gameobj_path_verified_names=verified_names,
        manager_objects=managers, matches=hits,
        related_original_assets=related,
        pose_consumer=dict(functions=pose_functions, rid_dependent_z_noise=noise, instruction_checks=checks,
            z_noise_constants=constants,
            observations=['2e1d200将给定姿态交给动态布局工厂，随后调用2e1cda0更新渲染姿态。',
                '2e1cda0使用入参已有XYZ与四元数，标准化四元数并读取缩放字节；Z另加由RID确定的偏移。',
                '2e1da60为RID哈希计算，不是地表采样或土地中心查找。'],
            boundary='此消费者不提供底板初始姿态；仍需追踪上游实例记录，不能把已有XYZ的消费误当作位置生成。'),
        prior_scope_extension='Earlier599-archive probe covered root/SFC/*.sfc; this original Cache/data/world archive was outside that stated scope.',
        limits=[
            'QEntity scenery objects, native RID values and layout references do not by themselves identify a server-owned furniture instance or default template manifest.',
            'MapConfig assigns level_021JY to both map10019 and map260007; this cache does not by itself establish the dynamic planes_517315 resource set.',
            'Names such as Data.layout.1 are scene prefab names; no mapping to VillaTemplateDescTable template1 is established.',
            'GameObj short-name decoding and path hash checks are limited to the observed ASCII namespace; no unparsed long-string identity is invented.',
            'Term matches can be incidental bytes or unrelated scenery; retain their contexts rather than treating them as furniture proof.',
            'A negative result applies only to these explicit terms and this selected cache archive, not all client resources.',
            '原生指令来自历史解密转储，当前PE及各窗口独立留hash，不声称本轮执行游戏或逐字节运行时等价。',
        ], producer=dict(path=str(Path(__file__).resolve()), sha256=sha256(Path(__file__).read_bytes()).hexdigest()))
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf8')
    print(json.dumps(dict(output=str(output), entries=count, decoded_bytes=total_decoded,
        root_classes=dict(labels), layout_reference_count=len(references), hits=len(hits), positive_controls=len(positive)), ensure_ascii=False))
