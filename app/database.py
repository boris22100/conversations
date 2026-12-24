import logging
import os
import aiosqlite

DATA_DIR = os.getenv("DATA_DIR", "/data")

logger = logging.getLogger(__name__)
DB_PATH = os.path.join(DATA_DIR, "conversations.db")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
AVATAR_DIR = os.path.join(DATA_DIR, "avatars")

SCHEMA_VERSION = 11

COLUMN_MIGRATIONS: list[tuple[int, str, list[tuple[str, str, str]]]] = [
    (
        1,
        "Colonnes profil, présence, VIP, édition, épingles, réponses, TOTP 2FA et avatars webhooks",
        [
            ("users", "display_name", "display_name TEXT NOT NULL DEFAULT ''"),
            ("users", "bio", "bio TEXT NOT NULL DEFAULT ''"),
            ("users", "avatar", "avatar TEXT NOT NULL DEFAULT ''"),
            ("users", "status", "status TEXT NOT NULL DEFAULT 'online'"),
            ("users", "auto_away_minutes", "auto_away_minutes INTEGER NOT NULL DEFAULT 10"),
            ("users", "vip_user_ids", "vip_user_ids TEXT NOT NULL DEFAULT '[]'"),
            ("users", "totp_secret", "totp_secret TEXT NOT NULL DEFAULT ''"),
            ("users", "totp_enabled", "totp_enabled INTEGER NOT NULL DEFAULT 0"),
            ("users", "totp_backup_codes", "totp_backup_codes TEXT NOT NULL DEFAULT '[]'"),
            ("users", "totp_last_step", "totp_last_step INTEGER NOT NULL DEFAULT 0"),
            ("messages", "webhook_name", "webhook_name TEXT"),
            ("messages", "edited_at", "edited_at TEXT"),
            ("messages", "pinned", "pinned INTEGER NOT NULL DEFAULT 0"),
            ("messages", "reply_to_id", "reply_to_id INTEGER"),
            ("incoming_webhooks", "avatar", "avatar TEXT NOT NULL DEFAULT ''"),
            ("messages", "webhook_id", "webhook_id INTEGER REFERENCES incoming_webhooks(id) ON DELETE SET NULL"),
        ],
    ),
    (
        3,
        "Colonne OIDC subject sur users",
        [
            ("users", "oidc_sub", "oidc_sub TEXT NOT NULL DEFAULT ''"),
        ],
    ),
    (
        4,
        "Colonne sourdine par canal sur channel_reads",
        [
            ("channel_reads", "muted", "muted INTEGER NOT NULL DEFAULT 0"),
        ],
    ),
    (
        5,
        "Colonne token_version sur users (révocation immédiate des sessions, K5)",
        [
            ("users", "token_version", "token_version INTEGER NOT NULL DEFAULT 0"),
        ],
    ),
    (
        6,
        "Cloisonnement multi-Espaces (space_id sur channels, invites, outgoing_webhooks)",
        [
            ("channels", "space_id", "space_id INTEGER NOT NULL DEFAULT 1"),
            ("invites", "space_id", "space_id INTEGER NOT NULL DEFAULT 1"),
            ("outgoing_webhooks", "space_id", "space_id INTEGER NOT NULL DEFAULT 1"),
        ],
    ),
    (
        7,
        "Colonne avatar sur spaces (image personnalisée d'espace)",
        [
            ("spaces", "avatar", "avatar TEXT NOT NULL DEFAULT ''"),
        ],
    ),
    (
        8,
        "Réparation colonne avatar sur spaces (correctif migration v7)",
        [
            ("spaces", "avatar", "avatar TEXT NOT NULL DEFAULT ''"),
        ],
    ),
    (
        10,
        "Colonne email sur users (liaison OIDC par e-mail vérifié, M11)",
        [
            ("users", "email", "email TEXT NOT NULL DEFAULT ''"),
        ],
    ),
]

SQL_MIGRATIONS: list[tuple[int, str, str]] = [
    (
        2,
        "Tables sondages natifs (polls, poll_options, poll_votes)",
        """
        CREATE TABLE IF NOT EXISTS polls (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id INTEGER UNIQUE NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
            channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
            created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            question TEXT NOT NULL,
            multiple INTEGER NOT NULL DEFAULT 0,
            closed INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_polls_channel ON polls(channel_id);

        CREATE TABLE IF NOT EXISTS poll_options (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            poll_id INTEGER NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
            position INTEGER NOT NULL,
            label TEXT NOT NULL
        );

        CREATE INDEX IF NOT EXISTS idx_poll_options_poll ON poll_options(poll_id, position ASC);

        CREATE TABLE IF NOT EXISTS poll_votes (
            poll_id INTEGER NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
            option_id INTEGER NOT NULL REFERENCES poll_options(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            PRIMARY KEY (poll_id, option_id, user_id)
        );
        """,
    ),
    (
        3,
        "Index OIDC subject et table journal d'audit (audit_logs)",
        """
        CREATE UNIQUE INDEX IF NOT EXISTS idx_users_oidc_sub
            ON users(oidc_sub) WHERE oidc_sub != '';

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
            actor_username TEXT NOT NULL DEFAULT 'system',
            action TEXT NOT NULL,
            target_type TEXT NOT NULL DEFAULT '',
            target_id TEXT NOT NULL DEFAULT '',
            details TEXT NOT NULL DEFAULT '',
            ip_address TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_audit_logs_created
            ON audit_logs(id DESC);
        """,
    ),
    (
        6,
        "Tables spaces et space_members (Espaces isolés)",
        """
        CREATE TABLE IF NOT EXISTS spaces (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            slug TEXT UNIQUE NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            icon TEXT NOT NULL DEFAULT '',
            created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS space_members (
            space_id INTEGER NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            role TEXT NOT NULL DEFAULT 'member' CHECK(role IN ('owner', 'admin', 'member')),
            joined_at TEXT NOT NULL DEFAULT (datetime('now')),
            PRIMARY KEY (space_id, user_id)
        );

        CREATE INDEX IF NOT EXISTS idx_space_members_user ON space_members(user_id);
        CREATE INDEX IF NOT EXISTS idx_channels_space ON channels(space_id);
        CREATE INDEX IF NOT EXISTS idx_invites_space ON invites(space_id);
        """,
    ),
    (
        11,
        "Table sessions (sessions par appareil, C11)",
        """
        CREATE TABLE IF NOT EXISTS sessions (
            sid TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            created_at TEXT NOT NULL DEFAULT (datetime('now')),
            last_seen_at TEXT NOT NULL DEFAULT (datetime('now')),
            ip TEXT NOT NULL DEFAULT '',
            user_agent TEXT NOT NULL DEFAULT '',
            device_label TEXT NOT NULL DEFAULT ''
        );

        CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);
        """,
    ),
    (
        9,
        "Table unifiedpush_subscriptions (notifications push Android UnifiedPush)",
        """
        CREATE TABLE IF NOT EXISTS unifiedpush_subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            endpoint TEXT UNIQUE NOT NULL,
            device_label TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        CREATE INDEX IF NOT EXISTS idx_up_subs_user ON unifiedpush_subscriptions(user_id);
        """,
    ),
]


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


async def _ensure_column(db, table: str, col_name: str, column_def: str) -> None:
    if not column_def.lstrip().startswith(f"{col_name} "):
        raise ValueError(f"column_def doit commencer par '{col_name} ': {column_def!r}")
    cur = await db.execute(f"PRAGMA table_info({table})")
    existing_cols = {row["name"] for row in await cur.fetchall()}
    if col_name not in existing_cols:
        await db.execute(f"ALTER TABLE {table} ADD COLUMN {column_def}")


async def _apply_migrations(db) -> None:
    await db.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            version INTEGER PRIMARY KEY,
            description TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    ver_cur = await db.execute("PRAGMA user_version;")
    current_version = int((await ver_cur.fetchone())[0])

    app_cur = await db.execute("SELECT version FROM schema_migrations")
    applied_versions = {int(r["version"]) for r in await app_cur.fetchall()}

    col_map = {v: (desc, cols) for v, desc, cols in COLUMN_MIGRATIONS}
    sql_map = {v: (desc, script) for v, desc, script in SQL_MIGRATIONS}
    all_versions = sorted(set(col_map.keys()) | set(sql_map.keys()))

    for version in all_versions:
        if version <= current_version and version in applied_versions:
            continue
        desc = ""
        if version in col_map:
            desc, columns = col_map[version]
            for table, col_name, col_def in columns:
                await _ensure_column(db, table, col_name, col_def)
        if version == 8:
            cur = await db.execute("PRAGMA table_info(spaces)")
            sp_cols = {row["name"] for row in await cur.fetchall()}
            if "TEXT" in sp_cols:
                await db.execute('ALTER TABLE spaces DROP COLUMN "TEXT"')
        if version in sql_map:
            desc, script = sql_map[version]
            await db.executescript(script)
        await db.execute(
            "INSERT OR IGNORE INTO schema_migrations (version, description) VALUES (?, ?)",
            (version, desc),
        )
        await db.execute(f"PRAGMA user_version = {int(version)};")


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
                email TEXT NOT NULL DEFAULT '',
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
                oidc_sub TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS spaces (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                slug TEXT UNIQUE NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                icon TEXT NOT NULL DEFAULT '',
                avatar TEXT NOT NULL DEFAULT '',
                created_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TABLE IF NOT EXISTS unifiedpush_subscriptions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                endpoint TEXT UNIQUE NOT NULL,
                device_label TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_up_subs_user ON unifiedpush_subscriptions(user_id);

            CREATE TABLE IF NOT EXISTS sessions (
                sid TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                last_seen_at TEXT NOT NULL DEFAULT (datetime('now')),
                ip TEXT NOT NULL DEFAULT '',
                user_agent TEXT NOT NULL DEFAULT '',
                device_label TEXT NOT NULL DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions(user_id);

            CREATE TABLE IF NOT EXISTS space_members (
                space_id INTEGER NOT NULL REFERENCES spaces(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                role TEXT NOT NULL DEFAULT 'member' CHECK(role IN ('owner', 'admin', 'member')),
                joined_at TEXT NOT NULL DEFAULT (datetime('now')),
                PRIMARY KEY (space_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS channels (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                space_id INTEGER NOT NULL DEFAULT 1 REFERENCES spaces(id) ON DELETE CASCADE,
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
                muted INTEGER NOT NULL DEFAULT 0,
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

            CREATE TABLE IF NOT EXISTS polls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                message_id INTEGER UNIQUE NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
                channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
                created_by INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                question TEXT NOT NULL,
                multiple INTEGER NOT NULL DEFAULT 0,
                closed INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_polls_channel ON polls(channel_id);

            CREATE TABLE IF NOT EXISTS poll_options (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                poll_id INTEGER NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
                position INTEGER NOT NULL,
                label TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_poll_options_poll ON poll_options(poll_id, position ASC);

            CREATE TABLE IF NOT EXISTS poll_votes (
                poll_id INTEGER NOT NULL REFERENCES polls(id) ON DELETE CASCADE,
                option_id INTEGER NOT NULL REFERENCES poll_options(id) ON DELETE CASCADE,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                PRIMARY KEY (poll_id, option_id, user_id)
            );

            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
                actor_username TEXT NOT NULL DEFAULT 'system',
                action TEXT NOT NULL,
                target_type TEXT NOT NULL DEFAULT '',
                target_id TEXT NOT NULL DEFAULT '',
                details TEXT NOT NULL DEFAULT '',
                ip_address TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE INDEX IF NOT EXISTS idx_audit_logs_created
                ON audit_logs(id DESC);
            """
        )

        await _apply_migrations(db)

        await db.execute(
            """
            INSERT OR IGNORE INTO spaces (id, name, slug, description)
            VALUES (1, 'Principal', 'principal', 'Espace par défaut')
            """
        )
        await db.execute(
            """
            INSERT OR IGNORE INTO space_members (space_id, user_id, role)
            SELECT 1, id, CASE WHEN role = 'admin' THEN 'owner' ELSE 'member' END
            FROM users
            WHERE id NOT IN (SELECT DISTINCT user_id FROM space_members)
            """
        )

        await db.execute(
            "INSERT OR IGNORE INTO settings (key, value) VALUES ('jitsi_url', 'https://meet.jit.si')"
        )

        msg_cnt = (await (await db.execute("SELECT COUNT(*) as c FROM messages")).fetchone())["c"]
        fts_cnt = (await (await db.execute("SELECT COUNT(*) as c FROM messages_fts_docsize")).fetchone())["c"]
        if msg_cnt > 0 and fts_cnt == 0:
            await db.execute("INSERT INTO messages_fts(messages_fts) VALUES('rebuild');")

        # B9 : vérification d'intégrité au démarrage (rapide, ne bloque pas sur les grosses bases
        # comme integrity_check complet ; le contrôle complet tourne dans la maintenance journalière).
        qc_cur = await db.execute("PRAGMA quick_check(20);")
        qc_row = await qc_cur.fetchone()
        if not qc_row or (qc_row[0] != "ok"):
            problems = []
            while qc_row and len(problems) < 20:
                problems.append(str(qc_row[0]))
                qc_row = await qc_cur.fetchone()
            logger.error("SQLite quick_check KO au démarrage : %s", "; ".join(problems))

        await db.commit()
    finally:
        await db.close()
