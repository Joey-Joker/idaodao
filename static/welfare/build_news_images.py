"""仅生成本地福利说明小卡；资讯大图沿用原客户端横幅。"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
FONT = 'C:/Windows/Fonts/msyh.ttc'

def build():
    small = Image.new('RGB', (480, 240), '#152b35')
    draw = ImageDraw.Draw(small)
    draw.rectangle((8, 8, 471, 231), outline='#5d8586', width=2)
    draw.text((38, 40), '福利说明', font=ImageFont.truetype(FONT, 48), fill='#ecdcb5')
    small.save(HERE / 'news_small.png')

if __name__ == '__main__':
    build()
