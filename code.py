import os
import threading
import sqlite3
from urllib.parse import urlparse

from flask import Flask, jsonify, request, redirect, make_response
from flask import render_template_string
from dotenv import load_dotenv

import telebot
from telebot import types

# =======================
# ENV / CONFIG
# =======================
load_dotenv()
BOT_TOKEN = "7507021227:AAFkEIGWch6jc64LFVLP2O0fuuSASJ9vBH0"
WEBAPP_BASE_URL = "https://vm48534.hosted-by.qwins.co/"
ADMIN_IDS = [8018529527]

if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN не задан. Укажите его в .env")

# URL мини-приложения
WEBAPP_URL = f"{WEBAPP_BASE_URL}/app"

# DB (SQLite файл рядом со скриптом)
DB_PATH = os.path.join(os.path.dirname(__file__), "db.db")

# =======================
# DB LAYER (SQLite)
# =======================
def db_connect():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def db_init():
    conn = db_connect()
    with conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS post (
                number INTEGER PRIMARY KEY,
                url TEXT NOT NULL
            )
        """)
    conn.close()

def db_list(search: str | None = None):
    conn = db_connect()
    cur = conn.cursor()
    if search:
        # Поиск по подстроке числа
        cur.execute("SELECT number, url FROM post WHERE CAST(number AS TEXT) LIKE ? ORDER BY number ASC", (f"%{search}%",))
    else:
        cur.execute("SELECT number, url FROM post ORDER BY number ASC")
    rows = cur.fetchall()
    conn.close()
    return [{"number": r["number"], "url": r["url"]} for r in rows]

def db_get(number: int):
    conn = db_connect()
    cur = conn.cursor()
    cur.execute("SELECT number, url FROM post WHERE number = ?", (number,))
    row = cur.fetchone()
    conn.close()
    return {"number": row["number"], "url": row["url"]} if row else None

def db_add(number: int, url: str):
    conn = db_connect()
    with conn:
        conn.execute("INSERT OR REPLACE INTO post(number, url) VALUES(?,?)", (number, url))
    conn.close()

def db_delete(number: int) -> bool:
    conn = db_connect()
    with conn:
        cur = conn.execute("DELETE FROM post WHERE number = ?", (number,))
        deleted = cur.rowcount > 0
    conn.close()
    return deleted

def db_update(number: int, url: str) -> bool:
    conn = db_connect()
    with conn:
        cur = conn.execute("UPDATE post SET url = ? WHERE number = ?", (url, number))
        updated = cur.rowcount > 0
    conn.close()
    return updated

db_init()

app = Flask(__name__)

WEBAPP_HTML = """
<!doctype html>
<html lang="ru">
<head>
  <meta charset="utf-8">
  <title>Мини-приложение</title>
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <script src="https://telegram.org/js/telegram-web-app.js"></script>
      <style>
          :root {
            --bg: rgba(0,0,0,0.6); /* затемнение поверх картинки */
            --text: #f2f2f2;
            --muted: #bdbdbd;
            --accent: #e63946; /* красный акцент */
            --card: rgba(20,20,20,0.85);
            --radius: 12px;
            --shadow: 0 4px 12px rgba(0,0,0,0.4);
          }
          * { box-sizing: border-box; }
          html, body {
            margin: 0;
            padding: 0;
            background: var(--bg);
            color: var(--text);
            font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif;
            background-image: url('/static/1.jpg');
            background-size: cover;
            background-position: center;
            background-attachment: fixed;
          }
          .container {
            max-width: 600px;
            margin: 0 auto;
            padding: 20px;
            background: var(--bg);
            backdrop-filter: blur(6px);
            border-radius: var(--radius);
            box-shadow: var(--shadow);
          }
          .header { margin-bottom: 18px; text-align: center; }
          h1 { font-size: 24px; margin: 0; letter-spacing: 0.5px; }
          .search {
            display: flex;
            gap: 8px;
            margin-bottom: 16px;
          }
          .search input {
            flex: 1;
            padding: 12px 14px;
            background: var(--card);
            color: var(--text);
            border: none;
            border-radius: var(--radius);
            outline: none;
            font-size: 16px;
            box-shadow: var(--shadow);
          }
          .search button {
            padding: 12px 16px;
            background: var(--accent);
            color: white;
            border: none;
            border-radius: var(--radius);
            font-weight: 600;
            cursor: pointer;
            box-shadow: var(--shadow);
            transition: transform 0.1s ease, box-shadow 0.1s ease;
          }
          .search button:hover {
            transform: translateY(-1px);
            box-shadow: 0 6px 14px rgba(0,0,0,0.5);
          }
          .help {
            color: var(--muted);
            font-size: 13px;
            margin-bottom: 14px;
            text-align: center;
          }
        .list {
          display: flex;
          flex-direction: column;
        }
        .plain-link {
        color: inherit;         /* Наследует цвет текста родителя */
        text-decoration: none; /* Убирает подчёркивание */
        cursor: pointer;       /* Курсор в виде руки при наведении */
        }
        .plain-link:hover {
        text-decoration: underline; /* Подчёркивание при наведении (опционально) */
        }
        .item {
          background: rgba(20, 20, 20, 0.85);
          padding: 16px;
          text-align: center;
          font-weight: 600;
          font-size: 18px;
          border-radius: var(--radius);
          box-shadow: var(--shadow);
          cursor: pointer;
          position: relative;
          overflow: hidden;
          transition: transform 0.1s ease, box-shadow 0.1s ease, background 0.15s ease;
          margin-bottom: 10px; /* 🔹 Отступ между элементами */
        }

        .list .item:last-child {
          margin-bottom: 0; /* чтобы внизу не было лишнего отступа */
        }

        .item:hover {
          transform: translateY(-1px);
          box-shadow: 0 6px 16px rgba(0,0,0,0.5);
          background: rgba(230, 57, 70, 0.9);
          color: white;
        }

        .item::after {
          content: "";
          position: absolute;
          background: rgba(255,255,255,0.3);
          border-radius: 50%;
          transform: scale(0);
          width: 100px;
          height: 100px;
          opacity: 0;
          pointer-events: none;
        }

        .item:active::after {
          transform: scale(2);
          opacity: 0;
          transition: transform 0.5s ease, opacity 0.5s ease;
        }

          .item:hover {
            transform: translateY(-1px);
            box-shadow: 0 6px 16px rgba(0,0,0,0.5);
            background: rgba(230,57,70,0.9);
            color: white;
          }
          .empty {
            padding: 18px;
            text-align: center;
            color: var(--muted);
            border: 1px dashed rgba(255,255,255,0.2);
            border-radius: var(--radius);
            background: rgba(0,0,0,0.4);
          }
          .footer {
            margin-top: 20px;
            text-align: center;
            color: var(--muted);
            font-size: 12px;
          }
    </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <h1>ВРП | База Данных</h1>
      <div></div>
    </div>

    <div class="search">
      <input id="q" type="text" inputmode="numeric" pattern="[0-9]*" placeholder="Введите номер поста: "/>
      <button id="btnSearch">Поиск</button>
    </div>
    <div class="help">Нажмите на номер, чтобы перейти к данным</div>

    <div id="list" class="grid"></div>
    <div id="empty" class="empty" style="display:none">Ничего не найдено.</div>

    <div class="footer">
      <a href="https://t.me/antipedof" class="plain-link"> · t.me/antipedof · </a>
    </div>

  </div>

<script>
  const tg = window.Telegram?.WebApp;
  tg?.expand?.();

  async function fetchPosts(q="") {
    const url = q ? `/api/posts?q=${encodeURIComponent(q)}` : '/api/posts';
    const res = await fetch(url, {cache: 'no-store'});
    return await res.json();
  }

  function render(items) {
    const list = document.getElementById('list');
    const empty = document.getElementById('empty');
    list.innerHTML = "";
    if (!items || items.length === 0) {
      empty.style.display = 'block';
      return;
    }
    empty.style.display = 'none';

    for (const it of items) {
      const btn = document.createElement('div');
      btn.className = 'item';
      btn.textContent = it.number;
      btn.onclick = () => {
        if (tg && tg.openLink) {
          tg.openLink(it.url); // корректно открывает в WebApp
        } else {
          window.open(it.url, '_blank');
        }
      };
      list.appendChild(btn);
    }
  }

  async function init() {
    const items = await fetchPosts();
    render(items);
  }

  document.getElementById('btnSearch').addEventListener('click', async () => {
    const q = document.getElementById('q').value.trim();
    const items = await fetchPosts(q);
    render(items);
  });
  document.getElementById('q').addEventListener('keydown', async (e) => {
    if (e.key === 'Enter') {
      const q = document.getElementById('q').value.trim();
      const items = await fetchPosts(q);
      render(items);
    }
  });

  init();
</script>
</body>
</html>
"""

@app.get("/app")
def webapp_page():
    # Можно проверить Referer/Origin для безопасности, но для простоты отдаем страницу.
    return render_template_string(WEBAPP_HTML)

@app.get("/api/posts")
def api_posts():
    q = request.args.get("q", "").strip()
    items = db_list(q if q else None)
    return jsonify(items)

@app.get("/")
def index_root():
    return redirect("/app", code=302)

# =======================
# TELEGRAM BOT
# =======================
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_IDS

@bot.message_handler(commands=["start"])
def handle_start(message: types.Message):
    kb = types.ReplyKeyboardMarkup(resize_keyboard=True)
    btn = types.KeyboardButton(text="Открыть мини-приложение", web_app=types.WebAppInfo(url=WEBAPP_URL))
    kb.add(btn)

    text = (
        "👋 <b>Войдите в приложение</b>\n\n"
        "Нажмите кнопку ниже, чтобы открыть мини-приложение. "
        "Там вы найдёте список номеров и сможете перейти по соответствующим ссылкам."
    )
    bot.send_message(message.chat.id, text, reply_markup=kb)

@bot.message_handler(commands=["admin"])
def handle_admin_help(message: types.Message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ Доступ запрещён. Вы не администратор.")
        return
    bot.reply_to(message,
        "<b>Админ-команды:</b>\n"
        "• <code>/add &lt;number&gt; &lt;url&gt;</code> — добавить/заменить ссылку\n"
        "• <code>/edit &lt;number&gt; &lt;url&gt;</code> — изменить ссылку\n"
        "• <code>/del &lt;number&gt;</code> — удалить запись\n"
        "• <code>/list</code> — вывести текущие записи"
    )

@bot.message_handler(commands=["list"])
def handle_list(message: types.Message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ Доступ запрещён.")
        return
    rows = db_list()
    if not rows:
        bot.reply_to(message, "База пуста.")
        return
    lines = [f"{r['number']}: {r['url']}" for r in rows[:100]]  # ограничим вывод первыми 100 строками
    more = "…" if len(rows) > 100 else ""
    bot.reply_to(message, "<b>Текущие записи:</b>\n" + "\n".join(lines) + more)

def _parse_two_args(text: str):
    # /add 10 https://example.com
    parts = text.split(maxsplit=2)
    if len(parts) < 3:
        return None, None
    try:
        number = int(parts[1])
    except ValueError:
        return None, None
    url = parts[2].strip()
    return number, url

def _valid_url(url: str) -> bool:
    try:
        u = urlparse(url)
        return u.scheme in ("http", "https") and bool(u.netloc)
    except Exception:
        return False

@bot.message_handler(commands=["add"])
def handle_add(message: types.Message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ Доступ запрещён.")
        return
    number, url = _parse_two_args(message.text)
    if number is None or not _valid_url(url):
        bot.reply_to(message, "Использование: <code>/add &lt;number&gt; &lt;url&gt;</code>")
        return
    db_add(number, url)
    bot.reply_to(message, f"✅ Добавлено: <b>{number}</b> → {url}")

@bot.message_handler(commands=["edit"])
def handle_edit(message: types.Message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ Доступ запрещён.")
        return
    number, url = _parse_two_args(message.text)
    if number is None or not _valid_url(url):
        bot.reply_to(message, "Использование: <code>/edit &lt;number&gt; &lt;url&gt;</code>")
        return
    exists = db_get(number)
    if not exists:
        bot.reply_to(message, f"Запись {number} не найдена. Используйте /add для создания.")
        return
    db_update(number, url)
    bot.reply_to(message, f"✏️ Обновлено: <b>{number}</b> → {url}")

@bot.message_handler(commands=["del"])
def handle_del(message: types.Message):
    if not is_admin(message.from_user.id):
        bot.reply_to(message, "⛔ Доступ запрещён.")
        return
    parts = message.text.split(maxsplit=1)
    if len(parts) < 2 or not parts[1].isdigit():
        bot.reply_to(message, "Использование: <code>/del &lt;number&gt;</code>")
        return
    number = int(parts[1])
    ok = db_delete(number)
    if ok:
        bot.reply_to(message, f"🗑 Удалено: <b>{number}</b>")
    else:
        bot.reply_to(message, f"Запись {number} не найдена.")

# =======================
# RUNNERS
# =======================
def run_flask():
    # host='0.0.0.0' чтобы работать за прокси/туннелем
    app.run(host="0.0.0.0", port=5173, debug=False)

def run_bot():
    # Long polling
    bot.infinity_polling(skip_pending=True, timeout=30)

if __name__ == "__main__":
    t = threading.Thread(target=run_flask, daemon=True)
    t.start()
    run_bot()
