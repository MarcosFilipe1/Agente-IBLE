#!/usr/bin/env python3
"""Publicador somente de saída para o WhatsApp via Evolution API.

Exemplos:
  python send.py text --text "Aviso"
  python send.py media --file aviso.jpg --caption "Legenda"
  python send.py text --text "Teste" --dry-run

O destino padrão vem de WHATSAPP_GROUP_JID. Este módulo não lê mensagens
recebidas e não possui operação de resposta.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
import os
import sys
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parent


def load_env() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for raw in env_file.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip())


load_env()


def required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value or value.startswith("troque-"):
        raise SystemExit(f"Configuração ausente ou provisória: {name}")
    return value


def config() -> tuple[str, str, str, str, str]:
    url = required("EVOLUTION_API_URL")
    key = required("EVOLUTION_API_KEY")
    group = os.environ.get("WHATSAPP_GROUP_JID", "").strip()
    instance = required("EVOLUTION_INSTANCE")
    approval = os.environ.get("WHATSAPP_APPROVAL_JID", "").strip()
    return url.rstrip("/") + "/", key, group, instance, approval


def call(method: str, path: str, payload: dict | None = None) -> dict:
    base, api_key, _, _, _ = config()
    body = None
    headers = {"apikey": api_key, "Accept": "application/json"}
    if payload is not None:
        body = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    request = Request(urljoin(base, path.lstrip("/")), data=body, headers=headers, method=method)
    try:
        with urlopen(request, timeout=60) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw) if raw else {}
    except HTTPError as exc:
        details = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"Evolution API respondeu HTTP {exc.code}: {details}") from exc
    except URLError as exc:
        raise SystemExit(f"Não foi possível acessar a Evolution API: {exc.reason}") from exc


def destination_and_instance() -> tuple[str, str]:
    return destination_and_instance_for("group")


def destination_and_instance_for(target: str) -> tuple[str, str]:
    _, _, group, instance, approval = config()
    if target == "approval":
        if not approval or approval.startswith("troque-"):
            raise SystemExit("Configure WHATSAPP_APPROVAL_JID para usar o fluxo de aprovação.")
        return approval, instance
    if not group or group.startswith("troque-"):
        raise SystemExit("Configure WHATSAPP_GROUP_JID para publicar no grupo.")
    return group, instance


def send_text(text: str, dry_run: bool, target: str) -> None:
    destination, instance = destination_and_instance_for(target)
    payload = {"number": destination, "text": text}
    if dry_run:
        print(json.dumps({"endpoint": f"/message/sendText/{instance}", "payload": payload}, ensure_ascii=False, indent=2))
        return
    result = call("POST", f"/message/sendText/{instance}", payload)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def send_media(file_path: str, caption: str, dry_run: bool, target: str) -> None:
    destination, instance = destination_and_instance_for(target)
    path = Path(file_path).expanduser().resolve()
    if not path.is_file():
        raise SystemExit(f"Arquivo não encontrado: {path}")
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    media_type = mime.split("/", 1)[0]
    payload = {
        "number": destination,
        "mediatype": media_type,
        "mimetype": mime,
        "caption": caption,
        "fileName": path.name,
        "media": base64.b64encode(path.read_bytes()).decode("ascii"),
    }
    if dry_run:
        preview = {**payload, "media": f"<base64 omitido: {path.stat().st_size} bytes>"}
        print(json.dumps({"endpoint": f"/message/sendMedia/{instance}", "payload": preview}, ensure_ascii=False, indent=2))
        return
    result = call("POST", f"/message/sendMedia/{instance}", payload)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def list_groups() -> None:
    _, _, _, instance, _ = config()
    groups = call("GET", f"/group/fetchAllGroups/{instance}?getParticipants=false")
    if not isinstance(groups, list):
        raise SystemExit("A Evolution API não retornou a lista de grupos esperada.")
    for group in groups:
        if isinstance(group, dict):
            subject = str(group.get("subject") or "(sem nome)")
            jid = str(group.get("id") or "")
            print(f"{subject}\t{jid}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("groups", help="List group names and JIDs from the connected WhatsApp instance")
    text = sub.add_parser("text")
    text.add_argument("--text", required=True)
    text.add_argument("--target", choices=("group", "approval"), default="group")
    text.add_argument("--dry-run", action="store_true")
    media = sub.add_parser("media")
    media.add_argument("--file", required=True)
    media.add_argument("--caption", default="")
    media.add_argument("--target", choices=("group", "approval"), default="group")
    media.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.command == "groups":
        list_groups()
    elif args.command == "text":
        send_text(args.text, args.dry_run, args.target)
    elif args.command == "media":
        send_media(args.file, args.caption, args.dry_run, args.target)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit("Interrompido.")

