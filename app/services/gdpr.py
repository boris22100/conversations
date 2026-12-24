"""Export RGPD : assemblage du zip — extrait de services/common.py (1.5 R3)."""

import json
import os
import re
from datetime import datetime, timezone
import zipfile

from .. import database as db_mod


def _build_gdpr_zip(
    zip_path: str,
    profile_data: dict,
    channels_data: list[dict],
    messages_data: list[dict],
    dm_messages_data: list[dict],
    reactions_data: list[dict],
    attachments_data: list[dict],
) -> None:
    exported_at = datetime.now(timezone.utc).isoformat()
    readme = (
        f"Export personnel RGPD — Conversations\n"
        f"Utilisateur : {profile_data['username']} (ID #{profile_data['id']})\n"
        f"Date d'export (UTC) : {exported_at}\n\n"
        f"Contenu de l'archive :\n"
        f"- profile.json : informations de profil et paramètres\n"
        f"- channels.json : canaux accessibles ({len(channels_data)})\n"
        f"- messages.json : messages publiés par le compte ({len(messages_data)})\n"
        f"- dm_messages.json : historique des messages directs ({len(dm_messages_data)})\n"
        f"- reactions.json : réactions ajoutées ({len(reactions_data)})\n"
        f"- attachments/ : pièces jointes et notes vocales envoyées ({len(attachments_data)})\n"
    )
    clean_attachments = []
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("README.txt", readme)
        zf.writestr("profile.json", json.dumps(profile_data, ensure_ascii=False, indent=2))
        zf.writestr("channels.json", json.dumps(channels_data, ensure_ascii=False, indent=2))
        zf.writestr("messages.json", json.dumps(messages_data, ensure_ascii=False, indent=2))
        zf.writestr("dm_messages.json", json.dumps(dm_messages_data, ensure_ascii=False, indent=2))
        zf.writestr("reactions.json", json.dumps(reactions_data, ensure_ascii=False, indent=2))

        avatar_file = profile_data.get("avatar") or ""
        if avatar_file:
            av_path = os.path.join(db_mod.AVATAR_DIR, os.path.basename(avatar_file))
            if os.path.isfile(av_path):
                zf.write(av_path, arcname=f"avatar/{os.path.basename(avatar_file)}")

        for att in attachments_data:
            stored = os.path.basename(att.get("stored_name") or "")
            safe_orig = re.sub(r"[^a-zA-Z0-9._-]", "_", os.path.basename(att.get("filename") or "fichier"))
            arcname = f"attachments/{att['id']}_{safe_orig}"
            src_path = os.path.join(db_mod.UPLOAD_DIR, stored) if stored else ""
            included = False
            if src_path and os.path.isfile(src_path):
                zf.write(src_path, arcname=arcname)
                included = True
            clean_attachments.append({
                "id": att["id"],
                "message_id": att["message_id"],
                "filename": att["filename"],
                "mime_type": att["mime_type"],
                "size": att["size"],
                "is_voice": bool(att["is_voice"]),
                "created_at": att["created_at"],
                "archive_path": arcname if included else None,
            })
        zf.writestr("attachments.json", json.dumps(clean_attachments, ensure_ascii=False, indent=2))
