import os, sqlite3, hashlib, secrets, uuid
from datetime import date, datetime
import requests
import streamlit as st
from dotenv import load_dotenv

load_dotenv()
DB_PATH = "wakeup_streamlit.db"
st.set_page_config(page_title="WakeUp", page_icon="🌅", layout="centered")

def db():
    con = sqlite3.connect(DB_PATH, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con

def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,
            salt TEXT NOT NULL, password_hash TEXT NOT NULL, created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS messages(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            role TEXT NOT NULL, content TEXT NOT NULL, created_at TEXT NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS task_done(
            user_id INTEGER NOT NULL, task_date TEXT NOT NULL, task_id INTEGER NOT NULL,
            PRIMARY KEY(user_id, task_date, task_id))""")

TASKS = [
    ("🌞", "Начни день спокойно", "Сделай 5 глубоких вдохов и назови одну вещь, за которую благодарен."),
    ("💧", "Выпей стакан воды", "Позаботься о себе с самого утра."),
    ("📝", "Запиши главную цель дня", "Выбери одну небольшую задачу, которая сделает день полезнее."),
    ("🚶", "Немного подвигайся", "Пройдись или сделай лёгкую разминку в течение 5 минут."),
    ("📵", "Побудь без телефона", "Отложи телефон на 10 минут и удели время себе.")
]

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 200_000).hex()
    return salt, digest

def register(username, password):
    salt, digest = hash_password(password)
    try:
        with db() as c:
            c.execute("INSERT INTO users(username,salt,password_hash,created_at) VALUES(?,?,?,?)",
                      (username, salt, digest, datetime.now().isoformat()))
        return True
    except sqlite3.IntegrityError:
        return False

def login(username, password):
    with db() as c:
        user = c.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
    if not user:
        return None
    _, digest = hash_password(password, user["salt"])
    return dict(user) if secrets.compare_digest(digest, user["password_hash"]) else None

def ask_ai(prompt, history):
    api_key = st.session_state.get("gigachat_key", "").strip() or os.getenv("GIGACHAT_API_KEY", "").strip()
    if not api_key:
        return ("Добавь ключ авторизации GigaChat в боковой панели, чтобы включить ИИ. "
                "Пока приложение работает в демонстрационном режиме.")

    scope = st.session_state.get("gigachat_scope", "GIGACHAT_API_PERS")
    messages = [{"role":"system","content":"Ты — доброжелательный помощник WakeUp. Отвечай по-русски, кратко и поддерживающе."}]
    messages.extend(history[-12:])
    messages.append({"role":"user","content":prompt})
    try:
        # Authorization Key exchanges for a short-lived access token.
        token_response = requests.post(
            "https://api.giga.chat/api/v2/oauth",
            headers={
                "Authorization": f"Basic {api_key}",
                "Content-Type": "application/x-www-form-urlencoded",
                "Accept": "application/json",
                "RqUID": str(uuid.uuid4()),
            },
            data={"scope": scope},
            timeout=30,
        )
        token_response.raise_for_status()
        access_token = token_response.json()["access_token"]

        response = requests.post(
            "https://api.giga.chat/api/v1/chat/completions",
            headers={"Authorization": f"Bearer {access_token}", "Content-Type": "application/json"},
            json={"model":"GigaChat", "messages":messages, "temperature":0.7},
            timeout=90,
        )
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"]
    except requests.exceptions.HTTPError as e:
        detail = ""
        try:
            detail = e.response.text[:1000]
        except Exception:
            pass
        return f"Ошибка GigaChat API: {e}. {detail}"
    except requests.exceptions.SSLError:
        return ("Не удалось проверить SSL-сертификат GigaChat. Установи актуальные "
                "обновления Windows и корневые сертификаты Минцифры, затем попробуй снова.")
    except Exception as e:
        return f"Не удалось связаться с GigaChat: {e}"

init_db()
if "user" not in st.session_state:
    st.session_state.user = None

st.title("🌅 WakeUp")
st.caption("Маленькие шаги к лучшему дню")

if not st.session_state.user:
    tab1, tab2 = st.tabs(["Войти", "Регистрация"])
    with tab1:
        with st.form("login"):
            username = st.text_input("Логин")
            password = st.text_input("Пароль", type="password")
            submitted = st.form_submit_button("Войти", use_container_width=True)
        if submitted:
            user = login(username.strip(), password)
            if user:
                st.session_state.user = user
                st.rerun()
            else:
                st.error("Неверный логин или пароль.")
    with tab2:
        with st.form("register"):
            new_username = st.text_input("Придумай логин")
            p1 = st.text_input("Пароль (не менее 8 символов)", type="password")
            p2 = st.text_input("Повтори пароль", type="password")
            submitted = st.form_submit_button("Создать аккаунт", use_container_width=True)
        if submitted:
            if len(new_username.strip()) < 3:
                st.error("Логин должен содержать минимум 3 символа.")
            elif len(p1) < 8:
                st.error("Пароль должен содержать минимум 8 символов.")
            elif p1 != p2:
                st.error("Пароли не совпадают.")
            elif register(new_username.strip(), p1):
                st.success("Аккаунт создан! Теперь войди во вкладке «Войти».")
            else:
                st.error("Такой логин уже занят.")
    st.stop()

user = st.session_state.user
with st.sidebar:
    st.success(f"Вы вошли как **{user['username']}**")
    st.subheader("Настройки GigaChat")
    st.text_input("Ключ авторизации GigaChat", type="password", key="gigachat_key",
                  help="Вставь Authorization Key из проекта GigaChat API в Sber Studio.")
    st.selectbox("Тип доступа", ["GIGACHAT_API_PERS", "GIGACHAT_API_B2B", "GIGACHAT_API_CORP"],
                 key="gigachat_scope")
    st.caption("Ключ хранится только в текущем сеансе приложения и не записывается в базу данных.")
    st.caption("Для работы нужен доступ к GigaChat API и интернет.")
    if st.button("Выйти", use_container_width=True):
        st.session_state.user = None
        st.rerun()

tabs = st.tabs(["🏠 Главная", "💬 Чат с ИИ", "📅 Задания", "📖 История"])
with tabs[0]:
    st.header(f"Привет, {user['username']}! 👋")
    st.write("Рад видеть тебя. Не обязательно менять всё сразу — достаточно одного маленького шага.")
    st.subheader("Фокус на сегодня")
    st.info("Выбери одну важную задачу и удели ей хотя бы 15 минут.")
    done_count = 0
    with db() as c:
        done_count = c.execute("SELECT COUNT(*) n FROM task_done WHERE user_id=? AND task_date=?",
                               (user["id"], date.today().isoformat())).fetchone()["n"]
    st.metric("Заданий выполнено сегодня", f"{done_count} / {len(TASKS)}")
with tabs[1]:
    st.header("💬 Чат с помощником")
    with db() as c:
        rows = c.execute("SELECT role,content FROM messages WHERE user_id=? ORDER BY id",
                         (user["id"],)).fetchall()
    for m in rows:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
    prompt = st.chat_input("Напиши, что у тебя на уме…")
    if prompt:
        with db() as c:
            c.execute("INSERT INTO messages(user_id,role,content,created_at) VALUES(?,?,?,?)",
                      (user["id"],"user",prompt,datetime.now().isoformat()))
        with st.chat_message("user"):
            st.markdown(prompt)
        history = [{"role":m["role"],"content":m["content"]} for m in rows]
        with st.chat_message("assistant"):
            with st.spinner("Думаю…"):
                answer = ask_ai(prompt, history)
            st.markdown(answer)
        with db() as c:
            c.execute("INSERT INTO messages(user_id,role,content,created_at) VALUES(?,?,?,?)",
                      (user["id"],"assistant",answer,datetime.now().isoformat()))
with tabs[2]:
    st.header("📅 Ежедневные задания")
    today = date.today().isoformat()
    with db() as c:
        completed = {r["task_id"] for r in c.execute(
            "SELECT task_id FROM task_done WHERE user_id=? AND task_date=?", (user["id"],today))}
    for i, (emoji,title,desc) in enumerate(TASKS):
        col1, col2 = st.columns([5,1])
        with col1:
            st.markdown(f"**{emoji} {title}**  \n{desc}")
        with col2:
            checked = i in completed
            if st.checkbox("Готово", value=checked, key=f"task_{today}_{i}", disabled=checked):
                with db() as c:
                    c.execute("INSERT OR IGNORE INTO task_done(user_id,task_date,task_id) VALUES(?,?,?)",
                              (user["id"],today,i))
                st.rerun()
        st.divider()
with tabs[3]:
    st.header("📖 История общения")
    with db() as c:
        rows = c.execute("SELECT role,content,created_at FROM messages WHERE user_id=? ORDER BY id DESC LIMIT 100",
                         (user["id"],)).fetchall()
    if not rows:
        st.info("Пока сообщений нет. Начни разговор во вкладке «Чат с ИИ».")
    for m in rows:
        label = "Ты" if m["role"] == "user" else "WakeUp"
        with st.expander(f"{label} · {m['created_at'][:16].replace('T',' ')}"):
            st.write(m["content"])
