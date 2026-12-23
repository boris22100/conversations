import asyncio
import sqlite3
from fastapi.testclient import TestClient

import app.database as db_mod
from app.main import app


def test_legacy_v05_backup_migrates_cleanly_to_current_schema(monkeypatch, tmp_path):
    legacy_db = tmp_path / "backup_v05.db"
    monkeypatch.setattr(db_mod, "DB_PATH", str(legacy_db))
    monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / "uploads"))
    monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / "avatars"))

    # 1. Construire une sauvegarde SQLite minimale de génération v0.5.0 (user_version = 0)
    conn = sqlite3.connect(legacy_db)
    conn.executescript(
        """
        PRAGMA user_version = 0;
        CREATE TABLE users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'member',
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            type TEXT NOT NULL,
            created_by INTEGER,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE channel_members (
            channel_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            joined_at TEXT NOT NULL DEFAULT (datetime('now')),
            PRIMARY KEY (channel_id, user_id)
        );
        CREATE TABLE messages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE channel_reads (
            user_id INTEGER NOT NULL,
            channel_id INTEGER NOT NULL,
            last_read_msg_id INTEGER NOT NULL DEFAULT 0,
            PRIMARY KEY (user_id, channel_id)
        );
        CREATE TABLE invites (
            code TEXT PRIMARY KEY,
            created_by INTEGER NOT NULL,
            max_uses INTEGER NOT NULL DEFAULT 1,
            uses INTEGER NOT NULL DEFAULT 0,
            expires_at TEXT,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE attachments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            message_id INTEGER NOT NULL,
            filename TEXT NOT NULL,
            stored_name TEXT NOT NULL,
            mime_type TEXT NOT NULL,
            size INTEGER NOT NULL,
            is_voice INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE reactions (
            message_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            emoji TEXT NOT NULL,
            PRIMARY KEY (message_id, user_id, emoji)
        );
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE incoming_webhooks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            token TEXT UNIQUE NOT NULL,
            created_by INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE outgoing_webhooks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_id INTEGER,
            name TEXT NOT NULL,
            target_url TEXT NOT NULL,
            trigger_word TEXT NOT NULL DEFAULT '',
            secret TEXT NOT NULL DEFAULT '',
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );
        CREATE TABLE push_subscriptions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            endpoint TEXT UNIQUE NOT NULL,
            p256dh TEXT NOT NULL,
            auth TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT (datetime('now'))
        );

        INSERT INTO users (id, username, password_hash, role) VALUES (1, 'boris_legacy', 'legacy_hash', 'admin');
        INSERT INTO channels (id, name, type, created_by) VALUES (1, 'général', 'public', 1);
        INSERT INTO channel_members (channel_id, user_id) VALUES (1, 1);
        INSERT INTO messages (id, channel_id, user_id, content) VALUES (1, 1, 1, 'Archive historique v0.5.0 préservée');
        """
    )
    conn.commit()
    conn.close()

    # 2. Exécuter init_db() comme au démarrage du conteneur après restauration
    asyncio.run(db_mod.init_db())

    # 3. Vérifier user_version == SCHEMA_VERSION, colonnes ajoutées et préservation des données + index FTS5
    check = sqlite3.connect(legacy_db)
    uv = check.execute("PRAGMA user_version;").fetchone()[0]
    assert uv == db_mod.SCHEMA_VERSION

    user_cols = {r[1] for r in check.execute("PRAGMA table_info(users);").fetchall()}
    assert {"oidc_sub", "totp_enabled", "vip_user_ids"}.issubset(user_cols)

    read_cols = {r[1] for r in check.execute("PRAGMA table_info(channel_reads);").fetchall()}
    assert "muted" in read_cols

    legacy_msg = check.execute("SELECT content FROM messages WHERE id = 1").fetchone()[0]
    assert legacy_msg == "Archive historique v0.5.0 préservée"

    fts_hit = check.execute("SELECT rowid FROM messages_fts WHERE messages_fts MATCH 'historique'").fetchone()
    assert fts_hit is not None and fts_hit[0] == 1
    check.close()

    # 4. Vérifier que l'application répond sur l'archive migrée
    with TestClient(app) as client:
        hz = client.get("/healthz")
        assert hz.status_code == 200
        assert hz.json()["status"] == "ok"


def test_migration_v6_and_broken_v7_repair_spaces_avatar(monkeypatch, tmp_path):
    """Vérifie l'ajout de spaces.avatar depuis v6 et la réparation d'une v7 ayant créé la colonne TEXT."""
    import asyncio
    import sqlite3

    for case_name, broken_v7 in (("from_v6", False), ("repair_v7", True)):
        db_file = tmp_path / f"{case_name}.db"
        conn = sqlite3.connect(db_file)
        conn.executescript(
            """
            CREATE TABLE schema_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            CREATE TABLE spaces (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                slug TEXT UNIQUE NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                icon TEXT NOT NULL DEFAULT '',
                created_by INTEGER,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            INSERT INTO spaces (id, name, slug, description, icon) VALUES (1, 'Principal', 'principal', '', '');
            INSERT INTO schema_migrations (version, description) VALUES
                (1, 'v1'), (2, 'v2'), (3, 'v3'), (4, 'v4'), (5, 'v5'), (6, 'v6');
            PRAGMA user_version = 6;
            """
        )
        if broken_v7:
            conn.executescript(
                """
                ALTER TABLE spaces ADD COLUMN TEXT NOT NULL DEFAULT '';
                INSERT INTO schema_migrations (version, description) VALUES (7, 'broken v7');
                PRAGMA user_version = 7;
                """
            )
        conn.commit()
        conn.close()

        monkeypatch.setattr(db_mod, "DB_PATH", str(db_file))
        monkeypatch.setattr(db_mod, "UPLOAD_DIR", str(tmp_path / f"up_{case_name}"))
        monkeypatch.setattr(db_mod, "AVATAR_DIR", str(tmp_path / f"av_{case_name}"))
        asyncio.run(db_mod.init_db())

        chk = sqlite3.connect(db_file)
        assert chk.execute("PRAGMA user_version;").fetchone()[0] == db_mod.SCHEMA_VERSION
        cols = {r[1] for r in chk.execute("PRAGMA table_info(spaces);").fetchall()}
        assert "avatar" in cols
        assert "TEXT" not in cols
        chk.close()
