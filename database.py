"""
database.py — слой работы с БД (SQLite + триггеры) для АРМ СИЗО
"""
import sqlite3
import hashlib
from pathlib import Path

DB_PATH = Path(__file__).parent / "sizo.db"

# ─── текущий пользователь сессии ───────────────────────────────────────────
_current_user: dict | None = None

def set_current_user(user):
    global _current_user
    _current_user = user

def get_current_user():
    return _current_user

# ─── пароли ────────────────────────────────────────────────────────────────
_SALT = "sizo_arm_v1_salt"

def hash_password(password: str) -> str:
    return hashlib.sha256((_SALT + password).encode()).hexdigest()

def verify_password(password: str, stored_hash: str) -> bool:
    return hash_password(password) == stored_hash

# ─── соединение ────────────────────────────────────────────────────────────
def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA journal_mode = WAL")
    return conn

# ─── запись аудита ─────────────────────────────────────────────────────────
def _log(conn: sqlite3.Connection, action: str, table: str, record_id, details: str):
    u = _current_user
    conn.execute(
        "INSERT INTO audit_log(user_id, username, action_type, table_name, record_id, details)"
        " VALUES(?,?,?,?,?,?)",
        (u["id"] if u else None, u["login"] if u else "system",
         action, table, record_id, details)
    )

# ══════════════════════════════════════════════════════════════════════════
# ИНИЦИАЛИЗАЦИЯ СХЕМЫ
# ══════════════════════════════════════════════════════════════════════════
def init_db():
    with get_connection() as conn:
        conn.executescript("""
-- ═══════════════════ ТАБЛИЦЫ ═══════════════════

CREATE TABLE IF NOT EXISTS staff (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name     TEXT    NOT NULL,
    login         TEXT    UNIQUE NOT NULL,
    password_hash TEXT    NOT NULL,
    role          TEXT    NOT NULL CHECK(role IN ('admin','user')),
    position      TEXT    NOT NULL,
    is_active     INTEGER NOT NULL DEFAULT 1,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS cells (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    number        TEXT    UNIQUE NOT NULL,
    block         TEXT    NOT NULL,
    capacity      INTEGER NOT NULL CHECK(capacity > 0),
    current_count INTEGER NOT NULL DEFAULT 0 CHECK(current_count >= 0),
    cell_type     TEXT    NOT NULL DEFAULT 'общая',
    notes         TEXT
);

CREATE TABLE IF NOT EXISTS detainees (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    last_name      TEXT NOT NULL,
    first_name     TEXT NOT NULL,
    middle_name    TEXT,
    dob            TEXT NOT NULL,
    gender         TEXT NOT NULL CHECK(gender IN ('М','Ж')),
    arrest_date    TEXT NOT NULL,
    release_date   TEXT,
    status         TEXT NOT NULL DEFAULT 'содержится'
                       CHECK(status IN ('содержится','освобождён','этапирован','в суде')),
    cell_id        INTEGER REFERENCES cells(id),
    case_number    TEXT,
    article        TEXT,
    investigator   TEXT,
    notes          TEXT,
    behavior_score INTEGER NOT NULL DEFAULT 50,
    tendencies     TEXT,
    created_at     TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS visits (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    detainee_id      INTEGER NOT NULL REFERENCES detainees(id) ON DELETE CASCADE,
    visitor_name     TEXT NOT NULL,
    visitor_relation TEXT NOT NULL,
    visit_date       TEXT NOT NULL,
    duration         INTEGER NOT NULL DEFAULT 60 CHECK(duration > 0),
    status           TEXT NOT NULL DEFAULT 'запланировано'
                         CHECK(status IN ('запланировано','проведено','отменено')),
    approved_by      INTEGER REFERENCES staff(id),
    notes            TEXT,
    created_at       TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS parcels (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    detainee_id   INTEGER NOT NULL REFERENCES detainees(id) ON DELETE CASCADE,
    sender_name   TEXT NOT NULL,
    received_date TEXT NOT NULL,
    contents      TEXT NOT NULL,
    weight        REAL CHECK(weight IS NULL OR weight > 0),
    status        TEXT NOT NULL DEFAULT 'принята'
                      CHECK(status IN ('принята','выдана','конфискована')),
    processed_by  INTEGER REFERENCES staff(id),
    notes         TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS movements (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    detainee_id  INTEGER NOT NULL REFERENCES detainees(id) ON DELETE CASCADE,
    from_cell_id INTEGER REFERENCES cells(id),
    to_cell_id   INTEGER REFERENCES cells(id),
    reason       TEXT NOT NULL,
    move_date    TEXT NOT NULL,
    escorted_by  INTEGER REFERENCES staff(id),
    notes        TEXT,
    created_at   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS behavior_records (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    detainee_id INTEGER NOT NULL REFERENCES detainees(id) ON DELETE CASCADE,
    event_type  TEXT NOT NULL CHECK(event_type IN ('positive','negative')),
    points      INTEGER NOT NULL,
    description TEXT NOT NULL,
    recorded_by INTEGER REFERENCES staff(id),
    event_date  TEXT NOT NULL DEFAULT (date('now','localtime')),
    created_at  TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS riddles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    question    TEXT NOT NULL,
    answer      TEXT NOT NULL,
    hint        TEXT,
    difficulty  TEXT NOT NULL DEFAULT 'средне'
                    CHECK(difficulty IN ('легко','средне','сложно')),
    category    TEXT DEFAULT 'загадки',
    solved_count INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS riddle_attempts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    riddle_id   INTEGER NOT NULL REFERENCES riddles(id),
    staff_id    INTEGER NOT NULL REFERENCES staff(id),
    is_correct  INTEGER NOT NULL DEFAULT 0,
    attempt_date TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS audit_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER REFERENCES staff(id),
    username    TEXT,
    action_type TEXT NOT NULL,
    table_name  TEXT NOT NULL,
    record_id   INTEGER,
    details     TEXT,
    timestamp   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);

-- ═══════════════════ ТРИГГЕРЫ ═══════════════════

-- 1. Проверка вместимости при добавлении заключённого
CREATE TRIGGER IF NOT EXISTS trg_capacity_check_insert
BEFORE INSERT ON detainees
WHEN NEW.cell_id IS NOT NULL AND NEW.status = 'содержится'
BEGIN
    SELECT RAISE(ABORT,'Камера заполнена: превышена максимальная вместимость')
    WHERE (SELECT current_count FROM cells WHERE id = NEW.cell_id)
          >= (SELECT capacity FROM cells WHERE id = NEW.cell_id);
END;

-- 2. Увеличить счётчик камеры при добавлении
CREATE TRIGGER IF NOT EXISTS trg_cell_inc_insert
AFTER INSERT ON detainees
WHEN NEW.cell_id IS NOT NULL AND NEW.status = 'содержится'
BEGIN
    UPDATE cells SET current_count = current_count + 1 WHERE id = NEW.cell_id;
END;

-- 3. Проверка вместимости при переводе / смене статуса
CREATE TRIGGER IF NOT EXISTS trg_capacity_check_update
BEFORE UPDATE OF cell_id, status ON detainees
WHEN NEW.cell_id IS NOT NULL AND NEW.status = 'содержится'
     AND (IFNULL(NEW.cell_id,-1) != IFNULL(OLD.cell_id,-1) OR OLD.status != 'содержится')
BEGIN
    SELECT RAISE(ABORT,'Камера заполнена: превышена максимальная вместимость')
    WHERE (SELECT current_count FROM cells WHERE id = NEW.cell_id)
          >= (SELECT capacity FROM cells WHERE id = NEW.cell_id);
END;

-- 4. Пересчёт счётчиков при изменении камеры / статуса
CREATE TRIGGER IF NOT EXISTS trg_cell_update_counts
AFTER UPDATE OF cell_id, status ON detainees
BEGIN
    UPDATE cells SET current_count = MAX(0, current_count - 1)
    WHERE id = OLD.cell_id
      AND OLD.cell_id IS NOT NULL
      AND OLD.status = 'содержится'
      AND (IFNULL(NEW.cell_id,-1) != OLD.cell_id OR NEW.status != 'содержится');
    UPDATE cells SET current_count = current_count + 1
    WHERE id = NEW.cell_id
      AND NEW.cell_id IS NOT NULL
      AND NEW.status = 'содержится'
      AND (IFNULL(OLD.cell_id,-1) != NEW.cell_id OR OLD.status != 'содержится');
END;

-- 5. Уменьшить счётчик при удалении заключённого
CREATE TRIGGER IF NOT EXISTS trg_cell_dec_delete
AFTER DELETE ON detainees
WHEN OLD.cell_id IS NOT NULL AND OLD.status = 'содержится'
BEGIN
    UPDATE cells SET current_count = MAX(0, current_count - 1) WHERE id = OLD.cell_id;
END;

-- 6. Автоматически обновить рейтинг поведения при добавлении события
CREATE TRIGGER IF NOT EXISTS trg_update_behavior_score
AFTER INSERT ON behavior_records
BEGIN
    UPDATE detainees
    SET behavior_score = MIN(100, MAX(0, IFNULL(behavior_score, 50) + NEW.points))
    WHERE id = NEW.detainee_id;
END;

-- 7. Счётчик решённых загадок
CREATE TRIGGER IF NOT EXISTS trg_riddle_solved_count
AFTER INSERT ON riddle_attempts
WHEN NEW.is_correct = 1
BEGIN
    UPDATE riddles SET solved_count = solved_count + 1 WHERE id = NEW.riddle_id;
END;

-- 8–11. Аудит удалений
CREATE TRIGGER IF NOT EXISTS trg_audit_detainee_del
AFTER DELETE ON detainees
BEGIN
    INSERT INTO audit_log(action_type,table_name,record_id,details,username)
    VALUES('DELETE','detainees',OLD.id,
           OLD.last_name||' '||OLD.first_name||IFNULL(' '||OLD.middle_name,'')
           ||' — запись удалена','trigger');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_visit_del
AFTER DELETE ON visits
BEGIN
    INSERT INTO audit_log(action_type,table_name,record_id,details,username)
    VALUES('DELETE','visits',OLD.id,
           'Посещение #'||OLD.id||' удалено (посетитель: '||OLD.visitor_name||')','trigger');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_parcel_del
AFTER DELETE ON parcels
BEGIN
    INSERT INTO audit_log(action_type,table_name,record_id,details,username)
    VALUES('DELETE','parcels',OLD.id,
           'Передача #'||OLD.id||' удалена (от '||OLD.sender_name||')','trigger');
END;

CREATE TRIGGER IF NOT EXISTS trg_audit_movement_del
AFTER DELETE ON movements
BEGIN
    INSERT INTO audit_log(action_type,table_name,record_id,details,username)
    VALUES('DELETE','movements',OLD.id,'Перемещение #'||OLD.id||' удалено','trigger');
END;
""")
        # ── Миграция: добавить поля если БД старая ──────────────────────
        for ddl in [
            "ALTER TABLE detainees ADD COLUMN behavior_score INTEGER NOT NULL DEFAULT 50",
            "ALTER TABLE detainees ADD COLUMN tendencies TEXT",
        ]:
            try:
                conn.execute(ddl)
            except Exception:
                pass
        conn.commit()

        # Дефолтный администратор
        if not conn.execute("SELECT id FROM staff WHERE role='admin' LIMIT 1").fetchone():
            conn.execute(
                "INSERT INTO staff(full_name,login,password_hash,role,position)"
                " VALUES(?,?,?,'admin','Начальник ИТ-отдела')",
                ("Администратор", "admin", hash_password("admin123"))
            )
            conn.commit()

        _seed_demo_data(conn)


def _seed_demo_data(conn: sqlite3.Connection):
    if conn.execute("SELECT COUNT(*) FROM cells").fetchone()[0] > 0:
        # Заполнить загадки если ещё нет
        if conn.execute("SELECT COUNT(*) FROM riddles").fetchone()[0] == 0:
            _seed_riddles(conn)
        return

    # Камеры
    conn.executemany(
        "INSERT INTO cells(number,block,capacity,cell_type) VALUES(?,?,?,?)",
        [("101","А",4,"общая"),  ("102","А",4,"общая"),
         ("103","А",2,"одиночная"), ("201","Б",6,"общая"),
         ("202","Б",4,"общая"),  ("203","Б",2,"карантин")]
    )
    # Сотрудники
    conn.executemany(
        "INSERT INTO staff(full_name,login,password_hash,role,position) VALUES(?,?,?,'user',?)",
        [("Иванов Пётр Сергеевич",   "ivanov",   hash_password("1234"), "Инспектор"),
         ("Смирнова Анна Владимировна","smirnova", hash_password("1234"),
          "Дежурный помощник начальника")]
    )
    # Заключённые (с рейтингом и склонностями)
    dets = [
        ("Петров","Алексей","Иванович","1985-04-12","М","2024-11-10",
         "содержится",1,"2024/001/01","ст. 158 ч.2 УК РФ","Козлов А.А.",
         72,"К сотрудничеству,К жалобам"),
        ("Сидоров","Дмитрий","Николаевич","1990-07-23","М","2025-01-15",
         "содержится",1,"2025/015/02","ст. 228 ч.3 УК РФ","Новикова Е.С.",
         38,"К нарушению режима,К торговле,К манипуляциям"),
        ("Кузнецова","Ирина","Павловна","1993-03-05","Ж","2025-02-28",
         "содержится",3,"2025/022/03","ст. 159 ч.3 УК РФ","Семёнов В.Г.",
         85,"К сотрудничеству"),
        ("Фёдоров","Николай","Алексеевич","1978-09-18","М","2024-12-05",
         "в суде",2,"2024/087/01","ст. 111 ч.1 УК РФ","Попов Д.И.",
         55,"К агрессии,К нарушению режима"),
        ("Морозов","Сергей","Дмитриевич","1982-11-30","М","2025-03-10",
         "содержится",4,"2025/031/04","ст. 162 ч.2 УК РФ","Козлов А.А.",
         21,"К побегу,К агрессии,К нарушению режима"),
    ]
    for d in dets:
        conn.execute(
            "INSERT INTO detainees(last_name,first_name,middle_name,dob,gender,arrest_date,"
            "status,cell_id,case_number,article,investigator,behavior_score,tendencies)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)", d
        )
    # Посещения
    conn.executemany(
        "INSERT INTO visits(detainee_id,visitor_name,visitor_relation,visit_date,duration,status)"
        " VALUES(?,?,?,?,?,?)",
        [(1,"Петрова М.И.","супруга","2025-04-10",60,"проведено"),
         (1,"Петров И.В.","отец","2025-04-25",60,"запланировано"),
         (2,"Сидорова Т.В.","мать","2025-04-12",30,"проведено"),
         (3,"Кузнецов П.О.","брат","2025-04-22",60,"запланировано")]
    )
    # Передачи
    conn.executemany(
        "INSERT INTO parcels(detainee_id,sender_name,received_date,contents,weight,status)"
        " VALUES(?,?,?,?,?,?)",
        [(1,"Петрова М.И.","2025-04-10","Продукты питания, одежда",4.5,"выдана"),
         (2,"Сидорова Т.В.","2025-04-11","Книги, средства гигиены",2.0,"принята"),
         (3,"Кузнецов П.О.","2025-04-15","Продукты питания",3.0,"принята")]
    )
    # Записи поведения
    behav = [
        (1,"positive",+10,"Помог при уборке корпуса",  "2025-04-05"),
        (1,"positive",+8, "Соблюдал распорядок дня",   "2025-04-10"),
        (1,"negative",-5, "Нарушил время отбоя",        "2025-04-01"),
        (2,"negative",-12,"Конфликт с сокамерником",    "2025-04-08"),
        (2,"negative",-8, "Попытка передачи запрещённого","2025-04-11"),
        (3,"positive",+15,"Примерное поведение (неделя)","2025-04-14"),
        (5,"negative",-25,"Попытка повредить решётку",  "2025-03-28"),
        (5,"negative",-10,"Отказ от выполнения работ",  "2025-04-02"),
    ]
    for b in behav:
        conn.execute(
            "INSERT INTO behavior_records(detainee_id,event_type,points,description,event_date)"
            " VALUES(?,?,?,?,?)", b
        )
    _seed_riddles(conn)
    conn.commit()


def _seed_riddles(conn: sqlite3.Connection):
    riddles = [
        ("Сижу за решёткой в темнице сырой — вскормлённый в неволе орёл молодой. "
         "Кто сидит за решёткой?",
         "Орёл", "Вспомни Пушкина", "легко", "классика"),

        ("У меня есть камера, но я не фотограф. У меня есть решётки, но я не клетка для животных. "
         "Что я такое?",
         "СИЗО / тюрьма", "Место, где содержатся подследственные", "легко", "загадки"),

        ("Чем дольше я сижу, тем меньше мне осталось. Что я?",
         "Срок заключения", "Отсчёт идёт в обратную сторону", "средне", "загадки"),

        ("Я слышу всё, но молчу. Я вижу всё, но не говорю. "
         "Только следователь заставит меня заговорить. Что я?",
         "Камера видеонаблюдения", "Я нахожусь в углу под потолком", "средне", "загадки"),

        ("Меня нельзя купить, но можно заработать хорошим поведением. "
         "Меня нельзя украсть, но можно лишиться в один миг. Что я?",
         "УДО (условно-досрочное освобождение)", "Мечта каждого арестанта", "средне", "загадки"),

        ("Утром открывают, вечером закрывают. У неё есть замок, но нет ключа у хозяина. Что это?",
         "Дверь камеры", "Хозяин — тот, кто сидит внутри", "легко", "загадки"),

        ("Три стены мои, четвёртая — чужая (в ней дыра с прутьями). Я сплю, ем и думаю здесь. "
         "Где я?",
         "Камера в СИЗО", "Окно — это и есть четвёртая стена", "легко", "загадки"),

        ("Я есть у каждого дела, но сам нигде не сижу. "
         "Меня читают судьи и адвокаты. Что я?",
         "Обвинительное заключение", "Самый важный документ в уголовном деле", "средне", "загадки"),

        ("Я хожу по коридорам ночью, но не привидение. "
         "Проверяю каждую дверь, но не вор. Кто я?",
         "Дежурный сотрудник / контролёр", "Я работаю, пока все спят", "легко", "загадки"),

        ("Меня передают через окошко, но это не деньги. "
         "Меня взвешивают, но это не золото. "
         "Меня ждут с нетерпением. Что я?",
         "Передача (посылка)", "Привет с воли", "легко", "загадки"),

        ("Одна идёт на свободу, другая — нет. У них один замок на двоих. Что это?",
         "Две стороны двери камеры", "Снаружи и изнутри", "сложно", "загадки"),

        ("Я работаю 24 часа в сутки, всё фиксирую, но никому ничего не рассказываю сам. "
         "Меня ведут руками. Что я?",
         "Журнал дежурного", "Главная книга СИЗО", "средне", "загадки"),

        ("Пришёл без ничего, ушёл с номером. Где побывал?",
         "В СИЗО на оформлении", "Тебе присвоили личный номер арестанта", "сложно", "загадки"),

        ("У меня тысяча страниц, но я не роман. "
         "Я решаю судьбы, но я не Бог и не карты Таро. Что я?",
         "Уголовное дело", "Хранится в прокуратуре и суде", "средне", "загадки"),

        ("Заключённый всегда хочет меня получить, но боится попросить. "
         "Адвокат помогает мне появиться. Что я?",
         "Оправдательный приговор", "Редкая птица в уголовном праве", "сложно", "загадки"),

        ("Меня носят на запястье, я не тикаю, не светится, "
         "но сотрудники всегда знают, где ты находишься. Что я?",
         "Электронный браслет", "Современный вариант надзора", "средне", "загадки"),

        ("Меня дают только хорошим. У плохих меня нет. "
         "Я живу в личном деле. Что я?",
         "Поощрение / благодарность", "Запись в личное дело за хорошее поведение", "средне", "загадки"),

        ("Меня все хотят, никто не хочет показывать, "
         "но у сотрудников я всегда на виду. Что я?",
         "Личное дело арестанта", "Папка с документами каждого заключённого", "сложно", "загадки"),

        ("Четыре стены, одно окно с решёткой, одна дверь с засовом. "
         "Сколько выходов из комнаты?",
         "Один (если только ты не супергерой)", "Считай внимательно", "легко", "загадки"),

        ("Я есть у каждого сотрудника, без меня нельзя войти и нельзя выйти. "
         "Я маленький, но очень важный. Что я?",
         "Ключ / пропуск", "Потерять меня — большая неприятность", "легко", "загадки"),
    ]
    conn.executemany(
        "INSERT INTO riddles(question,answer,hint,difficulty,category) VALUES(?,?,?,?,?)",
        riddles
    )


# ══════════════════════════════════════════════════════════════════════════
# АВТОРИЗАЦИЯ
# ══════════════════════════════════════════════════════════════════════════
def authenticate(login: str, password: str):
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM staff WHERE login=? AND is_active=1", (login,)
        ).fetchone()
    if row and verify_password(password, row["password_hash"]):
        return dict(row)
    return None

# ══════════════════════════════════════════════════════════════════════════
# СОТРУДНИКИ
# ══════════════════════════════════════════════════════════════════════════
def get_all_staff(search: str = "") -> list:
    s = f"%{search}%"
    q = "SELECT * FROM staff WHERE full_name LIKE ? OR login LIKE ? OR position LIKE ? ORDER BY full_name"
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(q, (s, s, s))]

def add_staff(full_name, login, password, role, position) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO staff(full_name,login,password_hash,role,position) VALUES(?,?,?,?,?)",
            (full_name, login, hash_password(password), role, position)
        )
        _log(conn, "INSERT", "staff", cur.lastrowid, f"Добавлен сотрудник: {full_name} ({login})")
        conn.commit()
        return cur.lastrowid

def update_staff(id, full_name, login, password, role, position):
    with get_connection() as conn:
        if password:
            conn.execute(
                "UPDATE staff SET full_name=?,login=?,password_hash=?,role=?,position=? WHERE id=?",
                (full_name, login, hash_password(password), role, position, id)
            )
        else:
            conn.execute(
                "UPDATE staff SET full_name=?,login=?,role=?,position=? WHERE id=?",
                (full_name, login, role, position, id)
            )
        _log(conn, "UPDATE", "staff", id, f"Обновлён сотрудник: {full_name}")
        conn.commit()

def toggle_staff_active(id, is_active: bool):
    with get_connection() as conn:
        conn.execute("UPDATE staff SET is_active=? WHERE id=?", (1 if is_active else 0, id))
        conn.commit()

def delete_staff(id):
    with get_connection() as conn:
        row = conn.execute("SELECT login FROM staff WHERE id=?", (id,)).fetchone()
        conn.execute("DELETE FROM staff WHERE id=?", (id,))
        _log(conn, "DELETE", "staff", id, f"Удалён сотрудник id={id}")
        conn.commit()

# ══════════════════════════════════════════════════════════════════════════
# КАМЕРЫ
# ══════════════════════════════════════════════════════════════════════════
def get_all_cells(search: str = "", block: str = "") -> list:
    cond = ["(number LIKE ? OR block LIKE ? OR cell_type LIKE ?)"]
    params: list = [f"%{search}%", f"%{search}%", f"%{search}%"]
    if block:
        cond.append("block=?"); params.append(block)
    q = "SELECT * FROM cells WHERE " + " AND ".join(cond) + " ORDER BY block, number"
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(q, params)]

def get_cell_options() -> list[tuple]:
    with get_connection() as conn:
        rows = conn.execute("SELECT id,number,block FROM cells ORDER BY block,number").fetchall()
    return [(r["id"], f"Камера №{r['number']} (Блок {r['block']})") for r in rows]

def add_cell(number, block, capacity, cell_type, notes) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO cells(number,block,capacity,cell_type,notes) VALUES(?,?,?,?,?)",
            (number, block, capacity, cell_type, notes or None)
        )
        _log(conn, "INSERT", "cells", cur.lastrowid, f"Добавлена камера №{number} блок {block}")
        conn.commit()
        return cur.lastrowid

def update_cell(id, number, block, capacity, cell_type, notes):
    with get_connection() as conn:
        conn.execute(
            "UPDATE cells SET number=?,block=?,capacity=?,cell_type=?,notes=? WHERE id=?",
            (number, block, capacity, cell_type, notes or None, id)
        )
        _log(conn, "UPDATE", "cells", id, f"Обновлена камера №{number}")
        conn.commit()

def delete_cell(id):
    with get_connection() as conn:
        row = conn.execute("SELECT number FROM cells WHERE id=?", (id,)).fetchone()
        occ = conn.execute("SELECT COUNT(*) FROM detainees WHERE cell_id=?", (id,)).fetchone()[0]
        if occ:
            raise ValueError(f"Камера занята: {occ} заключённых. Сначала переведите их.")
        conn.execute("DELETE FROM cells WHERE id=?", (id,))
        _log(conn, "DELETE", "cells", id, f"Удалена камера №{row['number'] if row else id}")
        conn.commit()

def get_cell_blocks() -> list[str]:
    with get_connection() as conn:
        rows = conn.execute("SELECT DISTINCT block FROM cells ORDER BY block").fetchall()
    return [r["block"] for r in rows]

# ══════════════════════════════════════════════════════════════════════════
# ЗАКЛЮЧЁННЫЕ
# ══════════════════════════════════════════════════════════════════════════
def get_all_detainees(search: str = "", status: str = "", cell_id=None) -> list:
    cond = [
        "(d.last_name LIKE ? OR d.first_name LIKE ? OR d.middle_name LIKE ?"
        " OR d.case_number LIKE ? OR d.article LIKE ? OR d.investigator LIKE ?)"
    ]
    s = f"%{search}%"
    params: list = [s, s, s, s, s, s]
    if status:
        cond.append("d.status=?"); params.append(status)
    if cell_id is not None:
        cond.append("d.cell_id=?"); params.append(cell_id)
    q = (f"SELECT d.*, c.number as cell_number, c.block as cell_block "
         f"FROM detainees d LEFT JOIN cells c ON d.cell_id=c.id "
         f"WHERE {' AND '.join(cond)} ORDER BY d.last_name, d.first_name")
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(q, params)]

def get_detainee_options() -> list[tuple]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT id,last_name,first_name,middle_name FROM detainees"
            " WHERE status IN ('содержится','в суде') ORDER BY last_name,first_name"
        ).fetchall()
    return [(r["id"], f"{r['last_name']} {r['first_name'][0]}."
             + (f"{r['middle_name'][0]}." if r["middle_name"] else "")) for r in rows]

def add_detainee(last_name, first_name, middle_name, dob, gender, arrest_date,
                 release_date, status, cell_id, case_number, article,
                 investigator, notes, behavior_score=50, tendencies=None) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO detainees(last_name,first_name,middle_name,dob,gender,arrest_date,"
            "release_date,status,cell_id,case_number,article,investigator,notes,"
            "behavior_score,tendencies) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (last_name, first_name, middle_name or None, dob, gender, arrest_date,
             release_date or None, status, cell_id or None, case_number or None,
             article or None, investigator or None, notes or None,
             behavior_score, tendencies or None)
        )
        _log(conn, "INSERT", "detainees", cur.lastrowid,
             f"Добавлен заключённый: {last_name} {first_name}, дело {case_number}")
        conn.commit()
        return cur.lastrowid

def update_detainee(id, last_name, first_name, middle_name, dob, gender, arrest_date,
                    release_date, status, cell_id, case_number, article,
                    investigator, notes, behavior_score=None, tendencies=None):
    with get_connection() as conn:
        conn.execute(
            "UPDATE detainees SET last_name=?,first_name=?,middle_name=?,dob=?,gender=?,"
            "arrest_date=?,release_date=?,status=?,cell_id=?,case_number=?,article=?,"
            "investigator=?,notes=? WHERE id=?",
            (last_name, first_name, middle_name or None, dob, gender, arrest_date,
             release_date or None, status, cell_id or None, case_number or None,
             article or None, investigator or None, notes or None, id)
        )
        if tendencies is not None:
            conn.execute("UPDATE detainees SET tendencies=? WHERE id=?", (tendencies, id))
        _log(conn, "UPDATE", "detainees", id, f"Обновлён заключённый: {last_name} {first_name}")
        conn.commit()

def delete_detainee(id):
    with get_connection() as conn:
        row = conn.execute("SELECT last_name,first_name FROM detainees WHERE id=?", (id,)).fetchone()
        conn.execute("DELETE FROM detainees WHERE id=?", (id,))
        _log(conn, "DELETE", "detainees", id,
             f"Удалён: {row['last_name']} {row['first_name'] if row else id}")
        conn.commit()

# ══════════════════════════════════════════════════════════════════════════
# ПОСЕЩЕНИЯ
# ══════════════════════════════════════════════════════════════════════════
def get_all_visits(search: str = "", status: str = "") -> list:
    cond = ["(v.visitor_name LIKE ? OR d.last_name LIKE ? OR d.first_name LIKE ? OR v.visitor_relation LIKE ?)"]
    s = f"%{search}%"
    params: list = [s, s, s, s]
    if status:
        cond.append("v.status=?"); params.append(status)
    q = (f"SELECT v.*, d.last_name||' '||d.first_name||IFNULL(' '||d.middle_name,'') as detainee_name "
         f"FROM visits v JOIN detainees d ON v.detainee_id=d.id "
         f"WHERE {' AND '.join(cond)} ORDER BY v.visit_date DESC")
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(q, params)]

def add_visit(detainee_id, visitor_name, visitor_relation, visit_date,
              duration, status, approved_by, notes) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO visits(detainee_id,visitor_name,visitor_relation,visit_date,"
            "duration,status,approved_by,notes) VALUES(?,?,?,?,?,?,?,?)",
            (detainee_id, visitor_name, visitor_relation, visit_date,
             duration, status, approved_by or None, notes or None)
        )
        _log(conn, "INSERT", "visits", cur.lastrowid,
             f"Посещение: {visitor_name} → #{detainee_id}, {visit_date}")
        conn.commit()
        return cur.lastrowid

def update_visit(id, detainee_id, visitor_name, visitor_relation, visit_date,
                 duration, status, approved_by, notes):
    with get_connection() as conn:
        conn.execute(
            "UPDATE visits SET detainee_id=?,visitor_name=?,visitor_relation=?,visit_date=?,"
            "duration=?,status=?,approved_by=?,notes=? WHERE id=?",
            (detainee_id, visitor_name, visitor_relation, visit_date,
             duration, status, approved_by or None, notes or None, id)
        )
        _log(conn, "UPDATE", "visits", id, f"Обновлено посещение #{id}")
        conn.commit()

def delete_visit(id):
    with get_connection() as conn:
        conn.execute("DELETE FROM visits WHERE id=?", (id,))
        _log(conn, "DELETE", "visits", id, f"Удалено посещение #{id}")
        conn.commit()

# ══════════════════════════════════════════════════════════════════════════
# ПЕРЕДАЧИ
# ══════════════════════════════════════════════════════════════════════════
def get_all_parcels(search: str = "", status: str = "") -> list:
    cond = ["(p.sender_name LIKE ? OR d.last_name LIKE ? OR d.first_name LIKE ? OR p.contents LIKE ?)"]
    s = f"%{search}%"
    params: list = [s, s, s, s]
    if status:
        cond.append("p.status=?"); params.append(status)
    q = (f"SELECT p.*, d.last_name||' '||d.first_name||IFNULL(' '||d.middle_name,'') as detainee_name "
         f"FROM parcels p JOIN detainees d ON p.detainee_id=d.id "
         f"WHERE {' AND '.join(cond)} ORDER BY p.received_date DESC")
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(q, params)]

def add_parcel(detainee_id, sender_name, received_date, contents, weight,
               status, processed_by, notes) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO parcels(detainee_id,sender_name,received_date,contents,weight,"
            "status,processed_by,notes) VALUES(?,?,?,?,?,?,?,?)",
            (detainee_id, sender_name, received_date, contents,
             float(weight) if weight else None, status, processed_by or None, notes or None)
        )
        _log(conn, "INSERT", "parcels", cur.lastrowid,
             f"Передача от {sender_name} → #{detainee_id}")
        conn.commit()
        return cur.lastrowid

def update_parcel(id, detainee_id, sender_name, received_date, contents, weight,
                  status, processed_by, notes):
    with get_connection() as conn:
        conn.execute(
            "UPDATE parcels SET detainee_id=?,sender_name=?,received_date=?,contents=?,"
            "weight=?,status=?,processed_by=?,notes=? WHERE id=?",
            (detainee_id, sender_name, received_date, contents,
             float(weight) if weight else None, status, processed_by or None, notes or None, id)
        )
        _log(conn, "UPDATE", "parcels", id, f"Обновлена передача #{id}")
        conn.commit()

def delete_parcel(id):
    with get_connection() as conn:
        conn.execute("DELETE FROM parcels WHERE id=?", (id,))
        _log(conn, "DELETE", "parcels", id, f"Удалена передача #{id}")
        conn.commit()

# ══════════════════════════════════════════════════════════════════════════
# ПЕРЕМЕЩЕНИЯ
# ══════════════════════════════════════════════════════════════════════════
def get_all_movements(search: str = "") -> list:
    s = f"%{search}%"
    q = """
        SELECT mv.*,
               d.last_name||' '||d.first_name||IFNULL(' '||d.middle_name,'') as detainee_name,
               cf.number as from_cell_num, ct.number as to_cell_num,
               st.full_name as escort_name
        FROM movements mv
        JOIN detainees d  ON mv.detainee_id  = d.id
        LEFT JOIN cells cf ON mv.from_cell_id = cf.id
        LEFT JOIN cells ct ON mv.to_cell_id   = ct.id
        LEFT JOIN staff st ON mv.escorted_by  = st.id
        WHERE d.last_name LIKE ? OR d.first_name LIKE ? OR mv.reason LIKE ?
        ORDER BY mv.move_date DESC
    """
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(q, (s, s, s))]

def add_movement(detainee_id, from_cell_id, to_cell_id, reason,
                 move_date, escorted_by, notes) -> int:
    with get_connection() as conn:
        if to_cell_id:
            conn.execute("UPDATE detainees SET cell_id=? WHERE id=?", (to_cell_id, detainee_id))
        cur = conn.execute(
            "INSERT INTO movements(detainee_id,from_cell_id,to_cell_id,reason,move_date,"
            "escorted_by,notes) VALUES(?,?,?,?,?,?,?)",
            (detainee_id, from_cell_id or None, to_cell_id or None, reason,
             move_date, escorted_by or None, notes or None)
        )
        _log(conn, "INSERT", "movements", cur.lastrowid,
             f"Перемещение #{detainee_id}: {from_cell_id}→{to_cell_id}")
        conn.commit()
        return cur.lastrowid

# ══════════════════════════════════════════════════════════════════════════
# РЕЙТИНГ ПОВЕДЕНИЯ
# ══════════════════════════════════════════════════════════════════════════
def get_behavior_records(detainee_id: int) -> list:
    q = """
        SELECT br.*, s.full_name as staff_name
        FROM behavior_records br
        LEFT JOIN staff s ON br.recorded_by = s.id
        WHERE br.detainee_id = ?
        ORDER BY br.event_date DESC, br.created_at DESC
    """
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(q, (detainee_id,))]

def add_behavior_record(detainee_id, event_type, points, description,
                        recorded_by, event_date) -> int:
    with get_connection() as conn:
        cur = conn.execute(
            "INSERT INTO behavior_records(detainee_id,event_type,points,description,"
            "recorded_by,event_date) VALUES(?,?,?,?,?,?)",
            (detainee_id, event_type, points, description, recorded_by or None, event_date)
        )
        _log(conn, "INSERT", "behavior_records", cur.lastrowid,
             f"Событие поведения #{detainee_id}: {points:+d} — {description}")
        conn.commit()
        return cur.lastrowid

def update_tendencies(detainee_id, tendencies: str):
    with get_connection() as conn:
        conn.execute("UPDATE detainees SET tendencies=? WHERE id=?", (tendencies, detainee_id))
        conn.commit()

def get_behavior_leaderboard() -> list:
    """Топ заключённых по рейтингу (и анти-топ)"""
    q = """
        SELECT id,
               last_name||' '||first_name||IFNULL(' '||middle_name,'') as full_name,
               behavior_score, status, tendencies
        FROM detainees ORDER BY behavior_score DESC
    """
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(q)]

# ══════════════════════════════════════════════════════════════════════════
# ЗАГАДКИ
# ══════════════════════════════════════════════════════════════════════════
def get_all_riddles(difficulty: str = "") -> list:
    with get_connection() as conn:
        if difficulty:
            rows = conn.execute(
                "SELECT * FROM riddles WHERE difficulty=? ORDER BY RANDOM()", (difficulty,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM riddles ORDER BY RANDOM()").fetchall()
    return [dict(r) for r in rows]

def get_random_riddle(difficulty: str = "") -> dict | None:
    with get_connection() as conn:
        if difficulty:
            r = conn.execute(
                "SELECT * FROM riddles WHERE difficulty=? ORDER BY RANDOM() LIMIT 1", (difficulty,)
            ).fetchone()
        else:
            r = conn.execute(
                "SELECT * FROM riddles ORDER BY RANDOM() LIMIT 1"
            ).fetchone()
    return dict(r) if r else None

def record_riddle_attempt(riddle_id: int, staff_id: int, is_correct: bool):
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO riddle_attempts(riddle_id,staff_id,is_correct) VALUES(?,?,?)",
            (riddle_id, staff_id, 1 if is_correct else 0)
        )
        conn.commit()

def get_riddle_stats(staff_id: int) -> dict:
    with get_connection() as conn:
        total   = conn.execute(
            "SELECT COUNT(*) FROM riddle_attempts WHERE staff_id=?", (staff_id,)
        ).fetchone()[0]
        correct = conn.execute(
            "SELECT COUNT(*) FROM riddle_attempts WHERE staff_id=? AND is_correct=1", (staff_id,)
        ).fetchone()[0]
        leaderboard = conn.execute("""
            SELECT s.full_name, COUNT(*) as correct_count
            FROM riddle_attempts ra JOIN staff s ON ra.staff_id = s.id
            WHERE ra.is_correct = 1
            GROUP BY ra.staff_id ORDER BY correct_count DESC LIMIT 5
        """).fetchall()
    return {
        "total": total, "correct": correct,
        "leaderboard": [dict(r) for r in leaderboard]
    }

# ══════════════════════════════════════════════════════════════════════════
# ЖУРНАЛ АУДИТА
# ══════════════════════════════════════════════════════════════════════════
def get_audit_log(action_type: str = "", table_name: str = "", search: str = "") -> list:
    cond = ["1=1"]; params: list = []
    if action_type:
        cond.append("action_type=?"); params.append(action_type)
    if table_name:
        cond.append("table_name=?"); params.append(table_name)
    if search:
        cond.append("(username LIKE ? OR details LIKE ?)")
        params += [f"%{search}%", f"%{search}%"]
    q = "SELECT * FROM audit_log WHERE " + " AND ".join(cond) + " ORDER BY timestamp DESC LIMIT 1000"
    with get_connection() as conn:
        return [dict(r) for r in conn.execute(q, params)]

# ══════════════════════════════════════════════════════════════════════════
# ДАШБОРД
# ══════════════════════════════════════════════════════════════════════════
def get_dashboard_stats() -> dict:
    with get_connection() as conn:
        total_d   = conn.execute("SELECT COUNT(*) FROM detainees WHERE status='содержится'").fetchone()[0]
        total_c   = conn.execute("SELECT COUNT(*) FROM cells").fetchone()[0]
        busy_c    = conn.execute("SELECT COUNT(*) FROM cells WHERE current_count>0").fetchone()[0]
        today_v   = conn.execute(
            "SELECT COUNT(*) FROM visits WHERE date(visit_date)=date('now','localtime')"
        ).fetchone()[0]
        planned_v = conn.execute("SELECT COUNT(*) FROM visits WHERE status='запланировано'").fetchone()[0]
        pending_p = conn.execute("SELECT COUNT(*) FROM parcels WHERE status='принята'").fetchone()[0]
        in_court  = conn.execute("SELECT COUNT(*) FROM detainees WHERE status='в суде'").fetchone()[0]
        low_score = conn.execute(
            "SELECT COUNT(*) FROM detainees WHERE behavior_score < 30 AND status='содержится'"
        ).fetchone()[0]
    return {
        "total_detainees": total_d, "total_cells": total_c,
        "busy_cells": busy_c,        "today_visits": today_v,
        "planned_visits": planned_v, "pending_parcels": pending_p,
        "in_court": in_court,        "low_score": low_score,
    }
