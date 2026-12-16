"""将生成配置与原 Lua、历史机器码和原 GFx 常量交叉核对。"""
import hashlib
import json
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
sys.path.insert(0,str(HERE.parent/'protocol'))
import native_fitting_seasons as seasons
from inspect_native import m

raw=seasons.SOURCE.read_bytes()
replacement=seasons.replacement_source()
assert replacement.startswith(raw), 'S6/S7 原源文本必须原样保留'
assert len(replacement)>len(raw)
original=raw.decode('utf8')
assert tuple(map(int,re.findall(r'\btaskId=(\d+)',original)))==seasons.TASKS
assert tuple(map(int,re.findall(r'\bluckyDrawID\s*=\s*(\d+)',original)))==tuple(p[0]for p in seasons.PAIRS)
suffix=replacement[len(raw):].decode('utf8')
assert re.findall(r'LuaCfg\[(\d+)\]=historic\(([^\n]+)\)',suffix)==[
 ('3','1,16,19,500,500,200,350'),('4','2,22,23,200,400,240,350'),
 ('5','3,26,27,200,400,240,350'),('6','4,28,29,200,400,240,350'),
 ('7','5,32,33,200,400,240,350')]
spec=seasons.processor_configuration()
assert bytes(spec['original'])==raw and bytes(spec['replacement'])==replacement
assert hashlib.sha256(replacement).hexdigest()==spec['replacement_sha256']
for c in spec['calls']:assert m.rd(c['call_va'],5).hex()==c['expected']
js=(seasons.HERE/'native_fitting_seasons.js').read_text('utf8')
guards=re.findall(r"\[(0x[0-9a-f]+),'([0-9a-f]+)'\]",js)
assert len(guards)==13
for va,expected in guards:assert m.rd(int(va,16),len(expected)//2).hex()==expected,(va,expected)
assert m.rd(0x2dc17f6,6).hex()=='898630010000', 'book+130=原taskID'
assert m.rd(0x2dbfd22,8).hex()=='4863c2483bc7731b', '原RDX所选索引与RDI数组长度比较'
assert m.rd(0x2dbfd2a,15).hex()=='488d8b10010000e87a1899fd488bd0', '索引通过后原选项拷贝路径'
assert m.rd(0x2daf22a,3).hex()=='458bfe', 'R15D 从零开始遍历'
assert m.rd(0x2daf59a,3).hex()=='41ffc7', 'R15D 是LuaCfg递增索引'
assert m.rd(0x331a989,6).hex()=='488bcfff5010', '原remove调用原析构'
assert m.rd(0x2daedd6,4).hex()=='488d5914', 'manager+14用于原商店配置'
assert m.rd(0x2dbfda5,5).hex()=='e81604ffff', '原book入口调用原main open'
print('seven seasons static: exact original source, task/pool mapping, config thresholds, source/compiler hashes and all native callsite guards passed')
