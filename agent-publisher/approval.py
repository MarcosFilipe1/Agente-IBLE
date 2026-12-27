#!/usr/bin/env python3
"""WhatsApp approval gate for approved IBLE publications.

Create a request with ``request`` and keep ``serve`` running to receive
Evolution API MESSAGES_UPSERT webhooks. Only allowlisted JIDs can approve.
"""

from __future__ import annotations

import argparse
import hmac
import json
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import tempfile
import threading
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = Path(__file__).resolve().parent / "state"
DB_PATH = STATE_DIR / "approvals.sqlite3"
DRIVE = ROOT / "agent-drive"
WHATSAPP = ROOT / "agent-whatsapp"
PUBLISHER = Path(__file__).resolve().parent / "publish.py"
CHANNELS = {"whatsapp", "instagram-story"}
CODE_PATTERN = re.compile(r"^\s*(APROVAR|REJEITAR)\s+([A-F0-9]{8})\s*$", re.IGNORECASE)


def load_environment() -> None:
    for env_path in (WHATSAPP / ".env", DRIVE / ".env", ROOT / "agent-insta" / ".env"):
        if not env_path.is_file():
            continue
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


load_environment()


def now() -> datetime:
    return datetime.now(timezone.utc)


def timestamp(value: datetime | None = None) -> str:
    return (value or now()).isoformat()


def database() -> sqlite3.Connection:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute(
        """CREATE TABLE IF NOT EXISTS approvals (
            code TEXT PRIMARY KEY,
            file_id TEXT NOT NULL,
            channels_json TEXT NOT NULL,
            caption TEXT NOT NULL,
            status TEXT NOT NULL,
            requested_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            decided_by TEXT,
            decided_at TEXT,
            result TEXT
        )"""
    )
    return connection


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value or value.startswith("troque-"):
        raise SystemExit(f"Configure {name} antes de usar a aprovação por WhatsApp.")
    return value


def approver_jids() -> set[str]:
    raw = os.environ.get("WHATSAPP_APPROVER_JIDS", "").strip()
    return {item.strip() for item in raw.split(",") if item.strip()}


def run(command: list[str], cwd: Path) -> str:
    result = subprocess.run(command, cwd=cwd, capture_output=True, text=True, check=False)
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        raise RuntimeError(detail[-1800:] or f"processo terminou com código {result.returncode}")
    return result.stdout.strip()


def download_for_preview(file_id: str, destination: Path) -> Path:
    destination.mkdir(parents=True, exist_ok=True)
    run(["node", "src/cli.mjs", "download", file_id, str(destination)], DRIVE)
    files = [path for path in destination.iterdir() if path.is_file()]
    if len(files) != 1:
        raise RuntimeError("O Drive não retornou exatamente um arquivo para a prévia.")
    return files[0]


def create_request(file_id: str, channels: list[str], caption: str) -> str:
    if not re.fullmatch(r"[\w-]+", file_id):
        raise SystemExit("ID de arquivo inválido.")
    if not channels or set(channels) - CHANNELS:
        raise SystemExit("Selecione whatsapp e/ou instagram-story.")
    if "whatsapp" in channels and not caption.strip():
        raise SystemExit("A legenda é obrigatória quando WhatsApp é um canal de publicação.")
    required("WHATSAPP_APPROVAL_JID")
    required("APPROVAL_WEBHOOK_TOKEN")

    code = secrets.token_hex(4).upper()
    created = now()
    with database() as connection:
        connection.execute(
            "INSERT INTO approvals (code,file_id,channels_json,caption,status,requested_at,expires_at) VALUES (?,?,?,?,?,?,?)",
            (code, file_id, json.dumps(list(dict.fromkeys(channels))), caption, "notified", timestamp(created), timestamp(created + timedelta(hours=24))),
        )

    try:
        with tempfile.TemporaryDirectory(prefix="ible-approval-") as temporary:
            media = download_for_preview(file_id, Path(temporary))
            message = (
                f"IBLE | Revisão de publicação\n"
                f"Arquivo: {media.name}\n"
                f"Canais: {', '.join(dict.fromkeys(channels))}\n"
                f"Aprovar: APROVAR {code}\n"
                f"Rejeitar: REJEITAR {code}\n"
                "Válido por 24 horas. Apenas responsáveis autorizados podem decidir.\n\n"
                f"Legenda: {caption.strip() or '(sem legenda)'}"
            )
            run(
                [sys.executable, "send.py", "media", "--target", "approval", "--file", str(media), "--caption", message],
                WHATSAPP,
            )
    except Exception as error:
        with database() as connection:
            connection.execute("UPDATE approvals SET status='notification_failed', result=? WHERE code=?", (str(error)[-1800:], code))
        raise SystemExit(f"Não foi possível enviar a prévia para aprovação: {error}") from error

    print(f"Pedido enviado ao WhatsApp de aprovação. Código: {code}")
    return code


def get_sender(data: dict) -> str:
    key = data.get("key") if isinstance(data.get("key"), dict) else {}
    remote = key.get("remoteJid") or data.get("remoteJid") or ""
    is_group = isinstance(remote, str) and remote.endswith("@g.us")
    participant = key.get("participant") or data.get("participant") or data.get("sender") or ""
    return str(participant if is_group and participant else remote)


def extract_text(data: dict) -> str:
    message = data.get("message") if isinstance(data.get("message"), dict) else {}
    if isinstance(message.get("conversation"), str):
        return message["conversation"]
    for key in ("extendedTextMessage", "imageMessage", "videoMessage", "documentMessage"):
        part = message.get(key)
        if isinstance(part, dict) and isinstance(part.get("text") or part.get("caption"), str):
            return part.get("text") or part.get("caption")
    return str(data.get("messageText") or "")


def webhook_message(payload: dict) -> tuple[str, str, str] | None:
    event = str(payload.get("event") or "").upper().replace(".", "_")
    if event != "MESSAGES_UPSERT":
        return None
    data = payload.get("data")
    if isinstance(data, list):
        if len(data) != 1:
            return None
        data = data[0]
    if not isinstance(data, dict):
        return None
    key = data.get("key") if isinstance(data.get("key"), dict) else {}
    from_me = key.get("fromMe", data.get("fromMe"))
    if not (from_me is False or from_me == "false"):
        return None
    configured_instance = os.environ.get("EVOLUTION_INSTANCE", "").strip()
    received_instance = str(payload.get("instance") or "").strip()
    if configured_instance and received_instance and configured_instance.casefold() != received_instance.casefold():
        return None
    approval_chat = required("WHATSAPP_APPROVAL_JID")
    remote_jid = str(key.get("remoteJid") or data.get("remoteJid") or "")
    if remote_jid != approval_chat:
        return None
    jid = get_sender(data)
    allowlist = approver_jids()
    if allowlist and jid not in allowlist:
        return None
    if approval_chat.endswith("@g.us") and (not jid or jid == approval_chat):
        return None
    match = CODE_PATTERN.fullmatch(extract_text(data))
    if not match:
        return None
    return match.group(1).upper(), match.group(2).upper(), jid


def notify_approval_chat(text: str) -> None:
    try:
        run([sys.executable, "send.py", "text", "--target", "approval", "--text", text], WHATSAPP)
    except Exception as error:
        print(f"Falha ao enviar confirmação de aprovação: {error}", file=sys.stderr)


def execute_publication(code: str, file_id: str, channels: list[str], caption: str, approver: str) -> None:
    try:
        output = run(
            [sys.executable, str(PUBLISHER), "--file-id", file_id, "--channels", *channels, "--caption", caption, "--approval-code", code],
            PUBLISHER.parent,
        )
        with database() as connection:
            connection.execute("UPDATE approvals SET status='published', result=? WHERE code=?", (output[-3000:], code))
        notify_approval_chat(f"IBLE: publicação {code} concluída. Aprovada por {approver}.")
    except Exception as error:
        with database() as connection:
            connection.execute("UPDATE approvals SET status='needs_review', result=? WHERE code=?", (str(error)[-3000:], code))
        notify_approval_chat(f"IBLE: publicação {code} precisa de conferência. Não reenvie sem verificar os canais.")


def decide(action: str, code: str, approver: str) -> str:
    with database() as connection:
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute("SELECT * FROM approvals WHERE code=?", (code,)).fetchone()
        if row is None:
            connection.rollback()
            return "Código de aprovação não encontrado."
        if row["status"] != "notified":
            connection.rollback()
            return f"Este pedido já foi processado ({row['status']})."
        if row["expires_at"] <= timestamp():
            connection.execute("UPDATE approvals SET status='expired' WHERE code=?", (code,))
            connection.commit()
            return "Este pedido expirou. Solicite uma nova prévia."
        if action == "REJEITAR":
            connection.execute(
                "UPDATE approvals SET status='rejected', decided_by=?, decided_at=? WHERE code=? AND status='notified'",
                (approver, timestamp(), code),
            )
            connection.commit()
            return f"Publicação {code} rejeitada."
        changed = connection.execute(
            "UPDATE approvals SET status='approved', decided_by=?, decided_at=? WHERE code=? AND status='notified'",
            (approver, timestamp(), code),
        ).rowcount
        connection.commit()
        if not changed:
            return "Este pedido já foi processado."
        channels = json.loads(row["channels_json"])
        worker = threading.Thread(
            target=execute_publication,
            args=(code, row["file_id"], channels, row["caption"], approver),
            daemon=True,
        )
        worker.start()
        return f"Publicação {code} aprovada. O envio foi iniciado; aviso quando terminar."


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if urlsplit(self.path).path == "/healthz":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(b'{"status":"ok"}')
            return
        self.send_error(404)

    def do_POST(self) -> None:
        expected = "/webhook/" + required("APPROVAL_WEBHOOK_TOKEN")
        if not hmac.compare_digest(urlsplit(self.path).path, expected):
            self.send_error(404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 1_000_000:
                self.send_error(413)
                return
            payload = json.loads(self.rfile.read(length))
            message = webhook_message(payload) if isinstance(payload, dict) else None
            if message:
                action, code, approver = message
                response = decide(action, code, approver)
                notify_approval_chat(response)
            self.send_response(200)
            self.send_header("Content-Length", "0")
            self.end_headers()
        except Exception as error:
            print(f"Webhook de aprovação rejeitado: {error}", file=sys.stderr)
            self.send_error(400)

    def log_message(self, format: str, *args: object) -> None:
        print("approval-webhook " + (format % args))


def serve() -> None:
    required("APPROVAL_WEBHOOK_TOKEN")
    required("WHATSAPP_APPROVAL_JID")
    bind = os.environ.get("APPROVAL_BIND", "0.0.0.0")
    port = int(os.environ.get("APPROVAL_PORT", "8091"))
    server = ThreadingHTTPServer((bind, port), Handler)
    print(f"WhatsApp approval webhook listening on {bind}:{port}")
    server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    request = sub.add_parser("request", help="Send a media preview to the WhatsApp approval chat")
    request.add_argument("--file-id", required=True)
    request.add_argument("--channels", nargs="+", choices=sorted(CHANNELS), required=True)
    request.add_argument("--caption", default="")
    sub.add_parser("serve", help="Receive approval decisions from Evolution webhooks")
    args = parser.parse_args()
    if args.command == "request":
        create_request(args.file_id, args.channels, args.caption)
    else:
        serve()


if __name__ == "__main__":
    main()

