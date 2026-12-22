import os
from PIL import Image, ImageDraw, ImageFont


def _load_font(size: int, bold: bool = False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "assets/fonts/DejaVuSans-Bold.ttf" if bold else "assets/fonts/DejaVuSans.ttf",
    ]
    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    return ImageFont.load_default()


def generate_square_news_card(
    output_path: str,
    brand_name: str,
    title: str,
    subtitle: str,
    time_gmt: str,
    forecast: str,
    previous: str,
    impact: str = "HIGH IMPACT",
    minutes_left: int = 15,
    flag_path: str | None = None,
    logo_path: str = "assets/logo.png",
):
    W, H = 1080, 1080
    img = Image.new("RGB", (W, H), (10, 11, 14))
    draw = ImageDraw.Draw(img)

    gold = (232, 192, 104)
    gold_soft = (185, 150, 82)
    red_bg = (155, 22, 28)
    card_bg = (22, 23, 28)
    border_gold = (125, 98, 46)
    green = (46, 204, 113)
    white = (242, 244, 248)

    draw.rounded_rectangle([20, 20, W - 20, H - 20], radius=32, outline=border_gold, width=3)

    if os.path.exists(logo_path):
        try:
            logo = Image.open(logo_path).convert("RGBA")
            w_l, h_l = logo.size
            crop = logo.crop((int(w_l * 0.2), int(h_l * 0.04), int(w_l * 0.8), int(h_l * 0.65))).resize((115, 115))
            img.paste(crop, (55, 48), crop)
        except Exception:
            pass

    draw.text((190, 58), brand_name, fill=gold, font=_load_font(44, bold=True))
    draw.text((190, 114), "ANALYZE • SIGNAL • DISCIPLINE", fill=gold_soft, font=_load_font(22, bold=False))

    if flag_path and os.path.exists(flag_path):
        try:
            flag = Image.open(flag_path).convert("RGBA").resize((92, 92))
            img.paste(flag, (W - 148, 56), flag)
        except Exception:
            pass

    draw.rounded_rectangle([720, 185, 1020, 245], radius=30, fill=red_bg, outline=(255, 95, 95), width=2)
    draw.text((755, 199), f"⚡ {impact}", fill=white, font=_load_font(28, bold=True))

    draw.text((60, 265), title[:28], fill=gold, font=_load_font(58, bold=True))
    draw.text((60, 342), subtitle, fill=gold_soft, font=_load_font(28, bold=False))

    boxes = [
        (60, "Time (GMT/UTC)", time_gmt, white),
        (385, "Forecast", f"{forecast} ▲", green),
        (710, "Previous", previous, gold),
    ]
    for x, label, val, color in boxes:
        draw.rounded_rectangle([x, 425, x + 310, 650], radius=22, fill=card_bg, outline=border_gold, width=2)
        draw.text((x + 24, 455), label, fill=(195, 200, 210), font=_load_font(26, bold=False))
        draw.text((x + 24, 525), val, fill=color, font=_load_font(54, bold=True))

    draw.rounded_rectangle([60, 710, W - 60, 845], radius=24, fill=red_bg, outline=(255, 110, 110), width=2)
    draw.text((155, 750), f"⚠️  Attention in {minutes_left} minutes", fill=white, font=_load_font(46, bold=True))

    draw.text(
        (60, 925),
        "XAU/USD   |   HIGH VOLATILITY EXPECTED   |   TRADE WITH PLAN",
        fill=gold_soft,
        font=_load_font(26, bold=True),
    )

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    img.save(output_path)
