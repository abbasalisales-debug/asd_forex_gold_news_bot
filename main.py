import requests
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
import os
from PIL import Image, ImageDraw, ImageFont

TOKEN = os.environ['TELEGRAM_TOKEN']
CHAT_ID = os.environ['CHAT_ID']
BLACK = (10, 10, 10)
GOLD = (212, 175, 55)
WHITE = (255, 255, 255)
RED = (220, 38, 38)
GREY = (160, 160, 160)

def make_image(currency, title, event_time, forecast, previous):
    W, H = 1080, 1350
    img = Image.new('RGB', (W, H), BLACK)
    draw = ImageDraw.Draw(img)
    draw.rectangle([20, 20, W-20, H-20], outline=GOLD, width=4)
    try:
        f_big = ImageFont.truetype("DejaVuSans-Bold.ttf", 62)
        f_med = ImageFont.truetype("DejaVuSans-Bold.ttf", 44)
        f_small = ImageFont.truetype("DejaVuSans.ttf", 36)
    except:
        f_big = ImageFont.load_default()
        f_med = f_big
        f_small = f_big
    draw.text((80, 80), "ASD FOREX GOLD", fill=GOLD, font=f_big)
    draw.text((80, 170), currency, fill=WHITE, font=f_med)
    draw.rounded_rectangle([80, 260, 480, 330], radius=15, fill=RED)
    draw.text((110, 275), "HIGH IMPACT", fill=WHITE, font=f_small)
    draw.text((80, 400), title[:28], fill=WHITE, font=f_big)
    draw.line([(80, 600), (W-80, 600)], fill=GOLD, width=3)
    draw.text((80, 650), f"TIME: {event_time.strftime('%H:%M')} GMT", fill=WHITE, font=f_med)
    draw.text((80, 750), f"FORECAST: {forecast}", fill=GOLD, font=f_med)
    draw.text((80, 850), f"PREVIOUS: {previous}", fill=GREY, font=f_med)
    draw.rounded_rectangle([80, 1000, W-80, 1120], radius=20, fill=RED)
    draw.text((120, 1035), "ATTENTION IN 15 MINUTES", fill=WHITE, font=f_med)
    path = "/tmp/news.png"
    img.save(path)
    return path

def get_news():
    url = "https://nfs.faireconomy.media/ff_calendar_thisweek.xml"
    r = requests.get(url, timeout=20)
    root = ET.fromstring(r.content)
    now = datetime.utcnow()
    for event in root.findall('event'):
        title = event.findtext('title')
        currency = event.findtext('country')
        impact = event.findtext('impact')
        date_str = event.findtext('date')
        time_str = event.findtext('time')
        forecast = event.findtext('forecast') or "-"
        previous = event.findtext('previous') or "-"
        if impact != 'High': continue
        if currency not in ['USD','EUR','GBP','JPY']: continue
        try:
            event_time = datetime.strptime(f"{date_str} {time_str}", "%m-%d-%Y %I:%M%p") + timedelta(hours=5)
        except: continue
        diff = (event_time - now).total_seconds()/60
        if 10 <= diff <= 20:
            img_path = make_image(currency, title, event_time, forecast, previous)
            url2 = f"https://api.telegram.org/bot{TOKEN}/sendPhoto"
            with open(img_path, 'rb') as f:
                requests.post(url2, data={'chat_id': CHAT_ID, 'caption': f"{currency} - {title}"}, files={'photo': f})
            print(f"Sent: {title}")

if __name__ == "__main__":
    get_news()
