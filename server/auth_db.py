import sqlite3
import os
from passlib.context import CryptContext

# 密码加密上下文
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

class AuthDB:
    def __init__(self, db_path="users.db"):
        self.db_path = db_path
        self._init_db()

    def _get_conn(self):
        return sqlite3.connect(self.db_path)

    def _init_db(self):
        """初始化数据库表"""
        with self._get_conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    password_hash TEXT NOT NULL,
                    role TEXT DEFAULT 'user',
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP
                )
            """)
            # 如果没有用户，创建一个默认管理员
            cursor = conn.execute("SELECT COUNT(*) FROM users")
            if cursor.fetchone()[0] == 0:
                admin_pwd = pwd_context.hash("admin123")
                conn.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                    ("admin", admin_pwd, "admin")
                )
            conn.commit()

    def get_user(self, username):
        """获取用户信息"""
        with self._get_conn() as conn:
            cursor = conn.execute(
                "SELECT username, password_hash, role FROM users WHERE username = ?",
                (username,)
            )
            row = cursor.fetchone()
            if row:
                return {"username": row[0], "password_hash": row[1], "role": row[2]}
        return None

    def list_users(self):
        """列表所有用户"""
        with self._get_conn() as conn:
            cursor = conn.execute("SELECT username, role, created_at FROM users")
            return [{"username": r[0], "role": r[1], "created_at": r[2]} for r in cursor.fetchall()]

    def add_user(self, username, password, role="user"):
        """添加新用户"""
        try:
            with self._get_conn() as conn:
                conn.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                    (username, pwd_context.hash(password), role)
                )
                conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def delete_user(self, username):
        """删除用户"""
        if username == "admin":
            return False # 禁止删除超级管理员
        with self._get_conn() as conn:
            cursor = conn.execute("DELETE FROM users WHERE username = ?", (username,))
            conn.commit()
            return cursor.rowcount > 0

    def update_password(self, username, new_password):
        """更新用户密码"""
        with self._get_conn() as conn:
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE username = ?",
                (pwd_context.hash(new_password), username)
            )
            conn.commit()
            return True
