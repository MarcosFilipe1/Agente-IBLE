#!/usr/bin/env python3
"""Publicação aprovada em canais selecionados, com arquivo após sucesso total."""

from __future__ import annotations

import argparse
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode


ROOT = Path(__file__).resolve().parent.parent
DRIVE = ROOT / "agent-drive"
WHATSAPP = ROOT / "agent-whatsapp"
INSTAGRAM = ROOT / "agent-insta"
STATE_FILE = Path(__file__).resolve().parent / "state" / "publications.json"
APPROVAL_DB = Path(__file__).resolve().parent / "state" / "approvals.sqlite3"
CHANNELS = ("whatsapp", "instagram-story")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {}
    return json.loads(STATE_FILE.read_text(encoding="utf-8"))


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    temporary = STATE_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, STATE_FILE)


def require_approval(code: str, file_id: str, channels: list[str], caption: str) -> None:
    if not APPROVAL_DB.is_file():
        raise SystemExit("Publicação bloqueada: nenhum pedido de aprovação do WhatsApp foi encontrado.")
    with sqlite3.connect(APPROVAL_DB, timeout=30) as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            "SELECT file_id, channels_json, caption, status, decided_by FROM approvals WHERE code=?",
            (code.upper(),),
        ).fetchone()
        if row is None:
            connection.rollback()
            raise SystemExit("Publicação bloqueada: código de aprovação desconhecido.")
        approved_file, approved_channels_json, approved_caption, status, decided_by = row
        approved_channels = json.loads(approved_channels_json)
        if status != "approved" or not decided_by:
            connection.rollback()
            raise SystemExit("Publicação bloqueada: o pedido não tem uma aprovação válida pendente de envio.")
        if approved_file != file_id or set(approved_channels) != set(channels) or approved_caption != caption:
            connection.rollback()
            raise SystemExit("Publicação bloqueada: arquivo, canais ou legenda não correspondem ao pedido aprovado.")
        changed = connection.execute(
            "UPDATE approvals SET status='publishing' WHERE code=? AND status='approved'",
            (code.upper(),),
        ).rowcount
        if changed != 1:
            connection.rollback()
            raise SystemExit("Publicação bloqueada: o pedido de aprovação já foi consumido.")
        connection.commit()


def run(label: str, command: list[str], cwd: Path) -> str:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    if result.returncode:
        details = (result.stderr or result.stdout).strip()
        raise RuntimeError(f"{label} falhou (código {result.returncode}): {details[-1200:]}")
    return result.stdout.strip()


def drive_download(file_id: str, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    run("Download do Drive", ["node", "src/cli.mjs", "download", file_id, str(destination)], DRIVE)
    files = [path for path in destination.iterdir() if path.is_file()]
    if len(files) != 1:
        raise RuntimeError("O download não produziu exatamente um arquivo.")
    return files[0]


def publish_channel(channel: str, file_id: str, caption: str, local_file: Path | None) -> str:
    if channel == "whatsapp":
        if local_file is None:
            raise RuntimeError("Arquivo local ausente para WhatsApp.")
        return run(
            "Publicação no WhatsApp",
            [sys.executable, "send.py", "media", "--file", str(local_file), "--caption", caption],
            WHATSAPP,
        )
    if channel == "instagram-story":
        media_url = "https://drive.google.com/uc?" + urlencode({"export": "download", "id": file_id})
        return run(
            "Publicação no Instagram Story",
            [sys.executable, "publish.py", "story", "--url", media_url],
            INSTAGRAM,
        )
    raise RuntimeError(f"Canal desconhecido: {channel}")


def archive(file_id: str) -> str:
    return run("Arquivamento no Drive", ["node", "src/cli.mjs", "archive", file_id], DRIVE)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file-id", required=True, help="ID do arquivo no Google Drive")
    parser.add_argument("--channels", nargs="+", choices=CHANNELS, required=True)
    parser.add_argument("--caption", default="", help="Legenda do WhatsApp; Stories não usam legenda")
    parser.add_argument("--approval-code", required=True, help="Código aprovado pelo WhatsApp")
    parser.add_argument(
        "--retry-channel", action="append", choices=CHANNELS, default=[],
        help="Repetir um canal em estado needs_review depois de conferir que não publicou.",
    )
    args = parser.parse_args()

    if not re.fullmatch(r"[\w-]+", args.file_id):
        raise SystemExit("ID de arquivo inválido.")
    if "whatsapp" in args.channels and not args.caption.strip():
        raise SystemExit("Informe --caption quando o canal whatsapp estiver selecionado.")

    require_approval(args.approval_code, args.file_id, list(dict.fromkeys(args.channels)), args.caption)

    state = load_state()
    item = state.setdefault(args.file_id, {"channels": {}, "archived": False})
    requested = list(dict.fromkeys(args.channels))

    for channel in requested:
        status = item["channels"].get(channel, {}).get("status")
        if status == "published":
            print(f"{channel}: já publicado; pulando para evitar duplicidade.")
            continue
        if status == "publishing" and channel not in args.retry_channel:
            raise SystemExit(f"{channel}: estado publishing encontrado. Verifique o canal antes de tentar novamente.")
        if status == "needs_review" and channel not in args.retry_channel:
            raise SystemExit(f"{channel}: confira se houve publicação e repita com --retry-channel {channel} se não houve.")

        item["channels"][channel] = {"status": "publishing", "started_at": now()}
        item["updated_at"] = now()
        save_state(state)
        try:
            if channel == "whatsapp":
                with tempfile.TemporaryDirectory(prefix="ible-publish-") as temporary:
                    local_file = drive_download(args.file_id, Path(temporary))
                    result = publish_channel(channel, args.file_id, args.caption, local_file)
            else:
                result = publish_channel(channel, args.file_id, args.caption, None)
            item["channels"][channel] = {"status": "published", "published_at": now()}
            if result:
                item["channels"][channel]["result"] = result[-400:]
            item["updated_at"] = now()
            save_state(state)
            print(f"{channel}: publicado.")
        except Exception as error:
            item["channels"][channel] = {"status": "needs_review", "error": str(error), "updated_at": now()}
            item["updated_at"] = now()
            save_state(state)
            raise SystemExit(f"{channel}: falhou. O arquivo permanece na pasta de entrada. {error}") from error

    all_published = all(item["channels"].get(channel, {}).get("status") == "published" for channel in requested)
    if not all_published:
        raise SystemExit("Nem todos os canais selecionados foram publicados; o arquivo não foi arquivado.")

    try:
        result = archive(args.file_id)
        item["archived"] = True
        item["archived_at"] = now()
        item["updated_at"] = now()
        save_state(state)
        print("Todos os canais selecionados confirmaram sucesso; arquivo movido para JÁ USADAS.")
        if result:
            print(result)
    except Exception as error:
        item["archive_error"] = str(error)
        item["updated_at"] = now()
        save_state(state)
        raise SystemExit(f"Publicação concluída, mas o arquivo não foi arquivado. Corrija a autorização e execute novamente: {error}") from error


if __name__ == "__main__":
    main()

