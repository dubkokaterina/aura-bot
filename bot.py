import os
import json
from io import BytesIO
from flask import Flask, request
import telebot
from telebot.types import Update
from PIL import Image, ImageDraw, ImageFont

# === Налаштування токена ===
BOT_TOKEN = os.getenv("BOT_TOKEN")
if not BOT_TOKEN:
    raise RuntimeError("❌ BOT_TOKEN не встановлено")

EXTERNAL = os.getenv("RENDER_EXTERNAL_URL") or os.getenv("RENDER_EXTERNAL_HOSTNAME")
TEMPLATES_DIR = "templates"
TICKET_CAPTION = (
    "🎰 Твій квиток на STUDENT CASINO PARTY!\n\n"
    "🔹 На вході просто покажи цей квиток — і гра почнеться.\n"
    "Тебе чекають фішки aura, призи та сотні студентів у ритмі справжнього casino mood 💥\n\n"
    "❗ Квиток поверненню та обміну не підлягає.\n\n"
    "🔥 Готуй образ, удачу й гарний настрій — скоро роздамо всі карти 🃏\n\n"
    "Щоб бути в курсі оновлень і не пропустити головне:\n"
    "👉 https://t.me/auraparty_kv"
)

bot = telebot.TeleBot(BOT_TOKEN)
app = Flask(__name__)

# === Збереження та завантаження мета-даних ===
def save_meta(user_id, meta):
    os.makedirs(TEMPLATES_DIR, exist_ok=True)
    meta_path = os.path.join(TEMPLATES_DIR, f"{user_id}.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False)

def load_meta(user_id):
    meta_path = os.path.join(TEMPLATES_DIR, f"{user_id}.json")
    if os.path.exists(meta_path):
        with open(meta_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}

# === Прийом фото шаблону ===
@bot.message_handler(content_types=['photo'])
def receive_photo(message):
    user_id = message.from_user.id
    photos = message.photo
    if not photos:
        bot.send_message(message.chat.id, "❌ Не бачу фото. Спробуйте ще раз.")
        return
    photo = photos[-1]
    file_info = bot.get_file(photo.file_id)
    file = bot.download_file(file_info.file_path)
    bio = BytesIO(file)
    bio.seek(0)
    try:
        img = Image.open(bio).convert("RGBA")
    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Це не картинка. Помилка: {e}")
        return
    os.makedirs(TEMPLATES_DIR, exist_ok=True)
    save_path = os.path.join(TEMPLATES_DIR, f"{user_id}.png")
    img.save(save_path)
    meta = {"pos": "bottom_center", "font_size_ratio": 0.05}
    save_meta(user_id, meta)
    bot.send_message(message.chat.id, "✅ Шаблон збережено! Тепер надішліть ім’я для картки.")

# === Генерація картки з ім’ям ===
def render_name_on_template(template_path: str, name: str, meta=None):
    if meta is None:
        meta = {}
    im = Image.open(template_path).convert("RGBA")
    W, H = im.size
    ratio = float(meta.get("font_size_ratio", 0.12))
    font_size = max(18, int(H * ratio))
    # Шрифт гарантовано в репозиторії
    font_path = "DejaVuSans-Bold.ttf"
    if not os.path.exists(font_path):
        raise RuntimeError("❌ Додайте DejaVuSans-Bold.ttf поруч із ботом")
    font = ImageFont.truetype(font_path, font_size)
    text = name.strip()
    overlay = Image.new("RGBA", im.size, (255, 255, 255, 0))
    od = ImageDraw.Draw(overlay)
    bbox = od.textbbox((0,0), text, font=font)
    text_w, text_h = bbox[2]-bbox[0], bbox[3]-bbox[1]
    x = (W - text_w) / 2
    y = H - text_h - int(H*0.08)
    od.text((x, y), text, font=font, fill=(0,0,0,255))
    out_im = Image.alpha_composite(im, overlay)
    out = BytesIO()
    out_im.convert("RGB").save(out, format="PNG", quality=95)
    out.seek(0)
    return out

# === Обробка тексту (ім’я) ===
@bot.message_handler(content_types=['text'])
def handle_text(message):
    user_id = message.from_user.id
    template_path = os.path.join(TEMPLATES_DIR, f"{user_id}.png")
    if not os.path.exists(template_path):
        bot.send_message(message.chat.id, "❌ Шаблон не знайдено. Надішліть фото шаблону.")
        return
    meta = load_meta(user_id)
    name = message.text.strip()
    if not name:
        bot.send_message(message.chat.id, "❌ Надішліть ім’я (текст).")
        return
    try:
        img = render_name_on_template(template_path, name, meta)
    except Exception as e:
        bot.send_message(message.chat.id, f"❌ Помилка генерації: {e}")
        return
    bot.send_photo(message.chat.id, img, caption=TICKET_CAPTION)

# === Flask webhook ===
@app.route(f"/{BOT_TOKEN}", methods=["POST"])
def webhook():
    json_str = request.get_data().decode('utf-8')
    update = Update.de_json(json_str)
    bot.process_new_updates([update])
    return "ok", 200

# === Старт бота ===
if __name__ == "__main__":
    # Webhook на Render
    if EXTERNAL:
        try:
            bot.remove_webhook()
            webhook_url = f"https://{EXTERNAL}/{BOT_TOKEN}"
            resp = bot.set_webhook(url=webhook_url)
            print(f"✅ Webhook встановлено: {resp} -> {webhook_url}")
        except Exception as e:
            print(f"⚠️ Не вдалося поставити webhook: {e}")
    else:
        # Локально — polling
        print("🔧 Локальний запуск з polling")
        try:
            bot.remove_webhook()
        except Exception:
            pass
        bot.polling(none_stop=True)
    
    # Запуск Flask
    port = int(os.getenv("PORT", 10000))
    try:
        app.run(host="0.0.0.0", port=port)
    except Exception as e:
        print(f"⚠️ Flask run error (можливо вже працює polling): {e}")