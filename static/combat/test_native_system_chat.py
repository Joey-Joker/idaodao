"""Original1343 leaf and whole-wrapper CPU validation, no client process."""
from pathlib import Path
import struct,sys,unittest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]));sys.path.insert(0,str(HERE.parent/'mall'))
from emulate_empty_actor import CPU,OUTPUT
from native_system_chat import build_system_chat,build_system_chats


class SystemChatTests(unittest.TestCase):
    def test_chinese_coordinates_original_wrapper_and_all_fields(self):
        text='【离线话本】已击败谢晋。下一首领：许季鹰，坐标 (1234,5678)。'
        p=build_system_chat(text,server_time=1793456789)
        self.assertEqual(struct.unpack_from('>III',p),(len(p),0x1343,0x1343))
        cpu=CPU(p[8:])
        self.assertEqual(cpu.run(0x3b05e80),(0,len(p)-8))
        self.assertEqual(cpu.read(OUTPUT,4),0x1343)
        self.assertEqual(cpu.read(OUTPUT+4,4),1)
        row=OUTPUT+8
        self.assertEqual(cpu.read(row,4),28)
        self.assertEqual(cpu.read(row+4,4),0)
        self.assertEqual(cpu.read(row+8,8),0)
        raw=text.encode('utf8')+b'\0'
        self.assertEqual(cpu.bytes(row+0x10,len(raw)),raw)
        self.assertEqual(cpu.read(row+0x3158,4),1793456789)
        self.assertEqual(cpu.read(row+0x315c,4),0)

    def test_shengyuan_screen_notice_uses_separate_announcement_area(self):
        from native_system_chat import build_screen_notice
        text='获得成就【生缘】'
        p=build_screen_notice(text,server_time=1793456789)
        cpu=CPU(p[8:])
        self.assertEqual(cpu.run(0x3b05e80),(0,len(p)-8))
        self.assertEqual((cpu.read(OUTPUT,4),cpu.read(OUTPUT+4,4),cpu.read(OUTPUT+8,4)),(0x1343,1,13))
        raw=text.encode()+b'\0'
        self.assertEqual(cpu.bytes(OUTPUT+8+0x10,len(raw)),raw)
        self.assertEqual(cpu.read(OUTPUT+8+0x3158,4),1793456789)

    def test_multiple_notices_unicode_boundary_and_original_limits(self):
        texts=['背包已满，奖励已保留。','下一目标 (10,20)','话本已通关。','A'*3499,'完成']
        p=build_system_chats(texts,server_time=123)
        cpu=CPU(p[12:])
        self.assertEqual(cpu.run(0x3b02310),(0,len(p)-12))
        self.assertEqual(cpu.read(OUTPUT,4),5)
        for i,text in enumerate(texts):
            raw=text.encode('utf8')+b'\0'
            self.assertEqual(cpu.bytes(OUTPUT+4+i*0x3160+0x10,len(raw)),raw)
        # Native count>5 rejects independently of Python guard.
        bad=struct.pack('>I',6)+p[16:]
        self.assertNotEqual(CPU(bad).run(0x3b02310)[0],0)

    def test_every_short_body_and_bad_string_termination_rejected(self):
        p=build_system_chat('击败首领',server_time=1)
        for n in range(len(p)-12):
            self.assertNotEqual(CPU(p[12:12+n]).run(0x3b02310)[0],0)
        # Count4+entry16+RTF strlen4, then original string starts atbody24.
        raw=bytearray(p[12:]);n=struct.unpack_from('>I',raw,20)[0]
        raw[24+n-1]=65
        self.assertNotEqual(CPU(bytes(raw)).run(0x3b02310)[0],0)

    def test_builder_bounds(self):
        for text in ('','A'*3500,'中'*1167,'bad\0tail',None,'\ud800'):
            with self.assertRaises(ValueError):build_system_chat(text,server_time=1)
        for value in (True,2**31,1.5):
            with self.assertRaises(ValueError):build_system_chat('完成',server_time=value)
        for rows in ([],['a']*6,'abc'):
            with self.assertRaises(ValueError):build_system_chats(rows,server_time=1)


if __name__=='__main__':unittest.main()
