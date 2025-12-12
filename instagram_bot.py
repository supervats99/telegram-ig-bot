import os, logging, sqlite3, requests, signal, sys
from telegram import Update, InputFile
from telegram.ext import ApplicationBuilder, CommandHandler, MessageHandler, ContextTypes, filters
from dotenv import load_dotenv
from io import BytesIO

load_dotenv()
TOKEN = os.getenv("TELEGRAM_TOKEN")
if not TOKEN:
    raise RuntimeError("TELEGRAM_TOKEN not set")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DB = "sessions.db"
conn = sqlite3.connect(DB, check_same_thread=False)
cur = conn.cursor()
cur.execute("""CREATE TABLE IF NOT EXISTS sessions (
    chat_id INTEGER PRIMARY KEY,
    sessionid TEXT NOT NULL
)""")
conn.commit()

def save_session(chat_id, sessionid):
    cur.execute("REPLACE INTO sessions (chat_id, sessionid) VALUES (?, ?)", (chat_id, sessionid))
    conn.commit()

def get_session(chat_id):
    cur.execute("SELECT sessionid FROM sessions WHERE chat_id=?", (chat_id,))
    row = cur.fetchone()
    return row[0] if row else None

def delete_session(chat_id):
    cur.execute("DELETE FROM sessions WHERE chat_id=?", (chat_id,))
    conn.commit()

def get_ig_user(sessionid):
    headers = {"User-Agent":"Instagram 155.0.0.37.107","X-Requested-With":"XMLHttpRequest"}
    cookies = {"sessionid": sessionid}
    url = "https://i.instagram.com/api/v1/accounts/current_user/?edit=true"
    r = requests.get(url, headers=headers, cookies=cookies, timeout=10)
    if r.status_code != 200:
        raise Exception(f"Instagram HTTP error {r.status_code}")
    data = r.json()
    user = data.get("user")
    if not user:
        raise Exception("User data not found")
    return {
        "username": user.get("username"),
        "full_name": user.get("full_name"),
        "pfp": user.get("profile_pic_url_hd") or user.get("profile_pic_url")
    }

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Use /set <sessionid>, then /me to view IG info.")

async def set_session(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        return await update.message.reply_text("Usage: /set <sessionid>")
    sessionid = ' '.join(context.args).strip()
    chat_id = update.message.chat_id
    try:
        get_ig_user(sessionid)
        save_session(chat_id, sessionid)
        await update.message.reply_text("Session saved.")
    except Exception as e:
        await update.message.reply_text(f"Error: {e}")

async def me(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.message.chat_id
    sessionid = get_session(chat_id)
    if not sessionid:
        return await update.message.reply_text("No session saved! Use /set <sessionid>.")
    try:
        user = get_ig_user(sessionid)
        caption = f"Username: @{user['username']}\nFull name: {user['full_name']}"
        if user["pfp"]:
            img = requests.get(user["pfp"], timeout=10).content
            file = BytesIO(img); file.name = "pfp.jpg"
            await update.message.reply_photo(InputFile(file), caption=caption)
        else:
            await update.message.reply_text(caption)
    except Exception as e:
        await update.message.reply_text(f"Error fetching IG data: {e}")

async def clear(update: Update, context: ContextTypes.DEFAULT_TYPE):
    delete_session(update.message.chat_id)
    await update.message.reply_text("Session cleared.")

async def unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Commands: /set <sessionid>, /me, /clear")

def _shutdown(sig, frame):
    logger.info("Shutting down...")
    try: conn.close()
    except: pass
    sys.exit(0)

signal.signal(signal.SIGTERM, _shutdown)
signal.signal(signal.SIGINT, _shutdown)

async def main():
    app = ApplicationBuilder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("set", set_session))
    app.add_handler(CommandHandler("me", me))
    app.add_handler(CommandHandler("clear", clear))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, unknown))
    logger.info("Bot running...")
    await app.run_polling()

if __name__ == "__main__":
    import asyncio
    asyncio.run(main())
