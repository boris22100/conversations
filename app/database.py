import os
import aiosqlite

DATA_DIR = os.getenv("DATA_DIR", "/data")
DB_PATH = os.path.join(DATA_DIR, "conversations.db")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
AVATAR_DIR = os.path.join(DATA_DIR, "avatars")


async def get_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    os.makedirs(AVATAR_DIR, exist_ok=True)
    db = await aiosqlite.connect(DB_PATH, timeout=5.0)
    db.row_factory = aiosqlite.Row
    await db.execute("PRAGMA busy_timeout=5000;")
    await db.execute("PRAGMA foreign_keys=ON;")
    await db.execute("PRAGMA synchronous=NORMAL;")
    await db.execute("PRAGMA temp_store=MEMORY;")
    await db.execute("PRAGMA cache_size=-8000;")
    return db


async def _add_column_if_missing(db, table: str, column_def: str):
    try:
        await db.execute(f"ALTER TABLE {table} ADD COLUMN {column_def}")
    except Exception:
        pass


async def init_db():
    db = await get_db()
    try:
        await db.execute("PRAGMA journal_mode=WAL;")
        await db.execute("PRAGMA wal_autocheckpoint=1000;")
        await db.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'member',
                display_name TEXT NOT NULL DEFAULT '',
                bio TEXT NOT NULL DEFAULT '',
                avatar TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'online',
                auto_away_minutes INTEGER NOT NULL DEFAULT 10,
                vip_user_ids TEXT NOT NULL DEFAULT '[]',
                totp_secret TEXT NOT NULL DEFAULT '',
                totp_enabled INTEGER NOT NULL DEFAULT 0,
                totp_backup_codes TEXT NOT NULL DEFAULT '[]',
                totp_last_step INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                type TEXT NOT NULL CHECK(type IN ('public', 'private', 'dm')),
                created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS channel_members (
                channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                joined_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (channel_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                content TEXT NOT NULL,
                webhook_name TEXT,
                webhook_id INTEGER REFERENCES incoming_webhooks(id) ON DELETE SET NULL,
                edited_at TEXT,
                pinned INTEGER NOT NULL DEFAULT 0,
                reply_to_id INTEGER,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS channel_reads (
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
                last_read_msg_id INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (user_id, channel_id)
            );

            CREATE INDEX IF NOT EXISTS idx_messages_channel
                ON messages(channel_id, id DESC);

            CREATE TABLE IF NOT EXISTS invites (
                code TEXT PRIMARY KEY,
                created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                max_uses INTEGER NOT NULL DEFAULT 1,
                uses INTEGER NOT NULL DEFAULT 0,
                expires_at TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS attachments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
                filename TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                mime_type TEXT NOT NULL,
                size INTEGER NOT NULL,
                is_voice INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_attachments_message
                ON attachments(message_id);

            CREATE TABLE IF NOT EXISTS reactions (
                message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                emoji TEXT NOT NULL,
                PRIMARY KEY (message_id, user_id, emoji)
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
                content,
                content='messages',
                content_rowid='id'
            );

            CREATE TRIGGER IF NOT EXISTS messages_ai AFTER INSERT ON messages BEGIN
                INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content);
            END;

            CREATE TRIGGER IF NOT EXISTS messages_ad AFTER DELETE ON messages BEGIN
                INSERT INTO messages_fts(messages_fts, rowid, content) VALUES('delete', old.id, old.content);
            END;

            CREATE TRIGGER IF NOT EXISTS messages_au AFTER UPDATE ON messages BEGIN
                INSERT INTO messages_fts(messages_fts, rowid, content) VALUES('delete', old.id, old.content);
                INSERT INTO messages_fts(rowid, content) VALUES (new.id, new.content);
            END;

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS incoming_webhooks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                token TEXT UNIQUE NOT NULL,
                avatar TEXT NOT NULL DEFAULT '',
                created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS outgoing_webhooks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                channel_id INTEGER REFERENCES channels(id) ON DELETE CASCADE,
                name TEXT NOT NULL,
                target_url TEXT NOT NULL,
                trigger_word TEXT NOT NULL DEFAULT '',
                secret TEXT NOT NULL DEFAULT '',
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS push_subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                endpoint TEXT UNIQUE NOT NULL,
                p256dh TEXT NOT NULL,
                auth TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            """
        )

        # Migrations douces
        await _add_column_if_missing(db, "users", "display_name TEXT NOT NULL DEFAULT ''")
        await _add_column_if_missing(db, "users", "bio TEXT NOT NULL DEFAULT ''")
        await _add_column_if_missing(db, "users", "avatar TEXT NOT NULL DEFAULT ''")
        await _add_column_if_missing(db, "users", "status TEXT NOT NULL DEFAULT 'online'")
        await _add_column_if_missing(db, "users", "auto_away_minutes INTEGER NOT NULL DEFAULT 10")
        await _add_column_if_missing(db, "users", "vip_user_ids TEXT NOT NULL DEFAULT '[]'")
        await _add_column_if_missing(db, "messages", "webhook_name TEXT")
        await _add_column_if_missing(db, "messages", "edited_at TEXT")
        await _add_column_if_missing(db, "messages", "pinned INTEGER NOT NULL DEFAULT 0")
        await _add_column_if_missing(db, "messages", "reply_to_id INTEGER")
        await _add_column_if_missing(db, "users", "totp_secret TEXT NOT NULL DEFAULT ''")
        await _add_column_if_missing(db, "users", "totp_enabled INTEGER NOT NULL DEFAULT 0")
        await _add_column_if_missing(db, "users", "totp_backup_codes TEXT NOT NULL DEFAULT '[]'")
        await _add_column_if_missing(db, "users", "totp_last_step INTEGER NOT NULL DEFAULT 0")
        await _add_column_if_missing(db, "incoming_webhooks", "avatar TEXT NOT NULL DEFAULT ''")
        await _add_column_if_missing(db, "messages", "webhook_id INTEGER REFERENCES incoming_webhooks(id) ON DELETE SET NULL")

        await db.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('jitsi_url', 'https://meet.jit.si')"
        )

        cur = await db.execute("SELECT COUNT(*) as c FROM messages_fts")
        if (await cur.fetchone())["c"] == 0:
            await db.execute("INSERT INTO messages_fts(rowid, content) SELECT id, content FROM messages")

        await db.commit()
    finally:
        await db.close()
