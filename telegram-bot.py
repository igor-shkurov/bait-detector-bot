import logging
import pymorphy3
import os
import json
from telegram import Update, MessageOriginChannel, MessageOriginChat
from telegram.ext import Application, MessageHandler, filters, ContextTypes, CommandHandler

# --- 1. Setup & Configuration ---
morph = pymorphy3.MorphAnalyzer()
TOKEN = os.getenv("BOT_TOKEN")
ADMIN_ID = os.getenv("BOT_ADMIN_ID") 
MAX_STRIKES = 10
DATA_FILE = "user_strikes.json"

# Load existing baits from file
try:
    with open(DATA_FILE, "r") as f:
        user_strikes = json.load(f)
except (FileNotFoundError, json.JSONDecodeError):
    user_strikes = {}

POLITICAL_KEYWORDS = {

    # --- 🧑‍⚖️ Leaders / public figures ---
    'путин', 'трамп', 'нетаньяху', 'зеленский', 'байден', 'си',
    'маск', 'макрон', 'дуда', 'лукашенко', 'хаменеи', 'ким',
    'милей', 'моди', 'эрдоган', 'пашинян', 'алиев', 'токаев',
    'навальный', 'белоусов', 'мишустин', 'медведев', 'песков', 'лавров',
    'рубио', 'вэнс', 'камала', 'десантис',

    # --- 🌍 Countries / regions / cities ---
    'россия', 'рф', 'украина', 'сша', 'америка', 'китай', 'кнр', 'иран',
    'израиль', 'палестина', 'газа', 'тайвань', 'корея', 'кндр', 'южная',
    'беларусь', 'польша', 'германия', 'британия', 'франция', 'италия',
    'испания', 'португалия', 'швеция', 'норвегия', 'финляндия', 'дания',
    'швейцария', 'австрия', 'чехия', 'словакия', 'венгрия', 'румыния',
    'болгария', 'сербия', 'хорватия', 'словения', 'босния', 'албания',
    'греция', 'турция', 'саудовская', 'аравия', 'оаэ', 'индия',
    'пакистан', 'афганистан', 'япония', 'монголия', 'бразилия',
    'аргентина', 'мексика', 'канада', 'чили',

    'нато', 'ес', 'европа', 'азия', 'африка', 'восток',
    'брикс', 'оон', 'овд',

    'латвия', 'литва', 'эстония', 'киев', 'москва',

    # --- ⚔️ War / military / conflict ---
    'война', 'сво', 'спецоперация', 'вторжение', 'оккупация', 'обстрел',
    'ракета', 'дрон', 'бпла', 'пво', 'фронт', 'мобилизация', 'тцк',
    'всу', 'армия', 'оборона', 'артиллерия', 'танк', 'авиация',
    'пехота', 'удар', 'бомбардировка', 'захват', 'осада',
    'эскалация', 'деэскалация', 'потери', 'жертвы', 'военный',
    'конфликт', 'операция', 'вертолёт', 'истребитель', ' захват'

    'ввс', 'вмс', 'вкс',

    # --- 🏛️ Government / institutions ---
    'президент', 'выборы', 'голосование', 'депутат', 'госдума', 'кремль',
    'конгресс', 'сенат', 'правительство', 'министерство', 'указ', 'закон',
    'парламент', 'конституция', 'референдум', 'импичмент', 'коррупция',
    'бюджет', 'налоги', 'экономика', 'кризис', 'инфляция',
    'миграция', 'беженцы', 'гражданство', 'режим', 'нефть'
    'дипломатия', 'посол', 'резолюция',

    'иноагент', 'экстремизм', 'терроризм', 'митинг', 'протест', 'оппозиция',

    'мвд', 'фсб', 'сбу', 'пентагон', 'цру', 'ми6', 'разведка',
    'госдеп', 'совбез', 'вто', 'мвф', 'всемирный', 'банк',

    # --- 🧠 Ideology / narrative / propaganda ---
    'либерал', 'патриот', 'ватник', 'хохол', 'русофобия',
    'нацизм', 'фашизм', 'демократия', 'диктатура',
    'пропаганда', 'фейк', 'дезинформация',
    'запад', 'глобализм', 'суверенитет', 'популизм',
    'радикал', 'экстремист', 'радикализм',
    'цензура', 'свобода', 'информация', 'информационная', 'война'
}


logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)

# --- 2. Helper Functions ---

def save_strikes():
    with open(DATA_FILE, "w") as f:
        json.dump(user_strikes, f)

def get_political_score(text):
    """Counts unique political keywords in text using lemmatization."""
    if not text: return 0
    found_lemmas = set()
    words = text.lower().split()
    for word in words:
        clean_word = "".join(filter(str.isalpha, word))
        if not clean_word: continue
        lemma = morph.parse(clean_word)[0].normal_form
        if lemma in POLITICAL_KEYWORDS:
            found_lemmas.add(lemma)
    return len(found_lemmas)

# --- 3. Handlers ---

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    if not message or not message.from_user:
        return

    # 1. Strict Forward Check
    # If it's not a forward, we stop immediately.
    if not message.forward_origin:
        return

    # 2. Origin Check
    # We only care about forwards from Channels (public news groups) 
    # or other group Chats.
    is_from_target_source = isinstance(message.forward_origin, (MessageOriginChannel, MessageOriginChat))

    if not is_from_target_source:
        return

    # 3. Content Check
    text_to_check = message.text or message.caption or ""
    score = get_political_score(text_to_check)

    # Since you want ONLY forwarded messages to count, 
    # we use a score threshold of 1.
    if score > 1:
        user_id_int = message.from_user.id
        user_id_str = str(user_id_int) 
        username = message.from_user.username or message.from_user.first_name

        current_count = user_strikes.get(user_id_str, 0)

        # Increment with CAP
        if current_count < MAX_STRIKES:
            new_count = current_count + 1
            user_strikes[user_id_str] = new_count
            save_strikes()
        else:
            new_count = MAX_STRIKES

        # Response Logic
        if new_count >= MAX_STRIKES:
            await message.reply_text(f"🚫 @{username} словил {MAX_STRIKES}/{MAX_STRIKES} байтов. Почему так?")
        elif user_id_int == 463204200:
            await message.reply_text(f"🚨 Легенда байтов на связи. @{username}, специально для тебя: {new_count}/{MAX_STRIKES}.")
        else:
            await message.reply_text(f"⚠️ @{username}, заебал байтить. Твои байты: {new_count}/{MAX_STRIKES}")

        try:
            await message.delete()
        except Exception:
            pass

# --- Keep existing reset_strikes, reduce_strike, get_my_strikes, add_strike functions ---
# (They remain unchanged from your previous version)

async def reset_strikes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if int(update.effective_user.id) != int(ADMIN_ID): return
    if update.message.reply_to_message:
        target_id = str(update.message.reply_to_message.from_user.id)
        user_strikes[target_id] = 0
        save_strikes()
        await update.message.reply_text("✅ Байтов снова 0.")

async def reduce_strike(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if int(update.effective_user.id) != int(ADMIN_ID): return
    if update.message.reply_to_message:
        target_id = str(update.message.reply_to_message.from_user.id)
        current = user_strikes.get(target_id, 0)
        if current > 0:
            user_strikes[target_id] = current - 1
            save_strikes()
            await update.message.reply_text(f"📉 Ошибка вышла - минус байт. Счёт: {user_strikes[target_id]}/{MAX_STRIKES}")
        else:
            await update.message.reply_text("У него и так 0 байтов.")

async def get_my_strikes(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    count = user_strikes.get(user_id, 0)
    username = update.effective_user.first_name
    if count < 3:
        text = f"ℹ️ {username}, ты не такой уж и байтер: {count}/{MAX_STRIKES}"
    elif count < 6:
        text = f"ℹ️ {username}, ты конечно байтер, но до Онишко далеко: {count}/{MAX_STRIKES}"
    elif count < 9:
        text = f"ℹ️ {username}, ты почти перешел границу: {count}/{MAX_STRIKES}"
    else:
        text = f"ℹ️ {username}, ты байтовый чертила: {count}/{MAX_STRIKES}"
    await update.message.reply_text(text)

async def add_strike(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if int(update.effective_user.id) != int(ADMIN_ID): return
    if update.message.reply_to_message:
        target_user = update.message.reply_to_message.from_user
        target_id = str(target_user.id)
        username = target_user.username or target_user.first_name
        current = user_strikes.get(target_id, 0)
        if current < MAX_STRIKES:
            user_strikes[target_id] = current + 1
            save_strikes()
            new_count = user_strikes[target_id]
            if new_count >= MAX_STRIKES:
                await update.message.reply_text(f"🚫 @{username} получил последний байт. {new_count}/{MAX_STRIKES}.")
            else:
                await update.message.reply_text(f"📈 Байт добавлен вручную. @{username}: {new_count}/{MAX_STRIKES}")

def main():
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("reset", reset_strikes))
    app.add_handler(CommandHandler("reduce", reduce_strike))
    app.add_handler(CommandHandler("add", add_strike))
    app.add_handler(CommandHandler("baits", get_my_strikes))

    app.add_handler(MessageHandler(filters.TEXT | filters.CAPTION & (~filters.COMMAND), handle_message))
    print("Bot is running...")
    app.run_polling()

if __name__ == '__main__':
    main()
