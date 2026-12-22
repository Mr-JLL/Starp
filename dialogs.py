"""单用户会话。每轮完整写入，刷新或重启后从 SQLite 恢复。"""
import json
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path
from uuid import uuid4

DB_PATH = Path(__file__).with_name('.starp.sqlite3')


class Session:
    def __init__(self, id, title, history=None):
        self.id = id
        self.title = title
        self.history = [] if history is None else history


@contextmanager
def database():
    with closing(sqlite3.connect(DB_PATH)) as db, db:
        db.execute('''CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY, title TEXT NOT NULL, history TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 0)''')
        yield db


def create_session(title):
    session = Session(str(uuid4()), title)
    with database() as db:
        db.execute("INSERT INTO sessions(id,title,history) VALUES(?,?,'[]')",
                   (session.id, session.title))
    return session


def list_sessions():
    with database() as db:
        rows = db.execute('SELECT id,title FROM sessions ORDER BY rowid DESC')
        return [{'id': key, 'title': title} for key, title in rows]


def get_session(session_id):
    with database() as db:
        row = db.execute('SELECT title,history FROM sessions WHERE id=?', (session_id,)).fetchone()
    if row:
        return Session(session_id, row[0], json.loads(row[1]))


def delete_session(session_id):
    with database() as db:
        return db.execute('DELETE FROM sessions WHERE id=?', (session_id,)).rowcount == 1


class SessionChanged(Exception):
    pass


def add_turn(session, question, answer, sources=None, truncated=False):
    revision = len(session.history) // 2
    history = session.history.copy()
    history.append({'role': 'user', 'content': question})
    history.append({'role': 'assistant', 'content': answer,
                    'sources': sources or [], 'truncated': truncated})
    # 如果另一个请求先完成，不能用旧历史覆盖它，也不能恢复已删除的会话。
    with database() as db:
        updated = db.execute('UPDATE sessions SET history=?,revision=revision+1 WHERE id=? AND revision=?',
                             (json.dumps(history, ensure_ascii=False), session.id, revision))
        if not updated.rowcount:
            raise SessionChanged()
    session.history = history
