import os, requests
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime

TOKEN = os.getenv("TELEGRAM_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")

try:
    r = requests.get("https://data-asg.goldprice.org/dbXRates/USD", timeout=10).json()
    price = str(r["items"][0]["curr"]) + " $"
except:
    price = "2650 $"

img = Image.new("RGB", (1080, 1080), (12, 12, 12))
d = ImageDraw.Draw(img)
try:
    f1 = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 95)
    f2 = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 48)
    f3 = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 60)
except:
    f1 = f2 = f3 = ImageFont.load_default()

d.rectangle([50, 50, 1030, 1030], outline=(212,175,55), width=6)
d.text((80, 90), "ASD FOREX GOLD", fill=(212,175,55), font=f1)
d.text((80, 300), "GOLD PRICE", fill=(255,255,255), font=f2)
d.text((80, 380), price, fill=(255,215,0), font=f1)
d.text((80, 580), datetime.now().strftime("%Y-%m-%d  %H:%M"), fill=(180,180,180), font=f2)
d.text((80, 900), "@AsdForexGold", fill=(212,175,55), font=f3)
img.save("gold.png")

url = f"https://api.telegram.org/bot{TOKEN}/sendPhoto"
with open("gold.png", "rb") as f:
    requests.post(url, data={"chat_id": CHAT_ID, "caption": f"💰 سعر الذهب الآن: {price}\n\n📊 تحديث لحظي من ASD FOREX GOLD\n🔔 تابعنا @AsdForexGold"}, files={"photo": f})
print("Done")
