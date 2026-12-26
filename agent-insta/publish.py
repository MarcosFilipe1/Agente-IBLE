#!/usr/bin/env python3
"""Publica no Instagram pela API oficial da Meta. Sem dependências (só stdlib).

Uso:
  python3 publish.py image    --url URL.jpg  --caption "..."
  python3 publish.py reel     --url URL.mp4  --caption "..."
  python3 publish.py story    --url URL.jpg
  python3 publish.py carousel --urls URL1 URL2 [...] --caption "..."
  python3 publish.py quota
  python3 publish.py refresh-token
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def load_env() -> None:
    env_file = Path(__file__).with_name(".env")
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip())


load_env()
HOST = os.environ.get("GRAPH_HOST", "graph.instagram.com")
VERSION = os.environ.get("GRAPH_VERSION", "v25.0")
TOKEN = os.environ.get("INSTAGRAM_ACCESS_TOKEN", "")
IG_ID = os.environ.get("INSTAGRAM_USER_ID", "")


def api(method: str, path: str, params: dict) -> dict:
    params = {**params, "access_token": TOKEN}
    url = f"https://{HOST}/{VERSION}/{path}"
    data = None
    if method == "GET":
        url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(url, data=data, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        body = exc.read().decode(errors="replace")
        raise SystemExit(f"Erro da Meta ({exc.code}) em {method} /{path}:\n{body}") from exc


def require_config() -> None:
    missing = [n for n, v in [("INSTAGRAM_ACCESS_TOKEN", TOKEN),
                              ("INSTAGRAM_USER_ID", IG_ID)] if not v]
    if missing:
        raise SystemExit(f"Falta preencher no .env: {', '.join(missing)}")


def wait_finished(container_id: str, timeout_s: int = 300) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        status = api("GET", container_id, {"fields": "status_code,status"})
        code = status.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise SystemExit(f"Contêiner {container_id} falhou: {status}")
        time.sleep(5)
    raise SystemExit(f"Timeout esperando o contêiner {container_id} ficar FINISHED.")


def publish_container(container_id: str) -> str:
    wait_finished(container_id)
    result = api("POST", f"{IG_ID}/media_publish", {"creation_id": container_id})
    return result["id"]


def is_video(url: str) -> bool:
    return urllib.parse.urlparse(url).path.lower().endswith((".mp4", ".mov"))


def create_container(params: dict) -> str:
    return api("POST", f"{IG_ID}/media", params)["id"]


def publish_image(url: str, caption: str = "") -> str:
    return publish_container(create_container({"image_url": url, "caption": caption}))


def publish_reel(url: str, caption: str = "") -> str:
    return publish_container(create_container(
        {"media_type": "REELS", "video_url": url, "caption": caption}))


def publish_story(url: str) -> str:
    key = "video_url" if is_video(url) else "image_url"
    return publish_container(create_container({"media_type": "STORIES", key: url}))


def publish_carousel(urls: list, caption: str = "") -> str:
    if not 2 <= len(urls) <= 10:
        raise SystemExit("Carrossel precisa de 2 a 10 itens.")
    children = []
    for url in urls:
        params = {"is_carousel_item": "true"}
        if is_video(url):
            params.update({"media_type": "VIDEO", "video_url": url})
        else:
            params["image_url"] = url
        child = create_container(params)
        wait_finished(child)
        children.append(child)
    parent = create_container({
        "media_type": "CAROUSEL",
        "children": ",".join(children),
        "caption": caption,
    })
    return publish_container(parent)


PUBLISHERS = {
    "image": lambda a: publish_image(a.url, a.caption),
    "reel": lambda a: publish_reel(a.url, a.caption),
    "story": lambda a: publish_story(a.url),
    "carousel": lambda a: publish_carousel(a.urls, a.caption),
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("image", "reel", "story"):
        p = sub.add_parser(name)
        p.add_argument("--url", required=True)
        p.add_argument("--caption", default="")
    p = sub.add_parser("carousel")
    p.add_argument("--urls", nargs="+", required=True)
    p.add_argument("--caption", default="")
    sub.add_parser("quota")
    sub.add_parser("refresh-token")
    args = parser.parse_args()

    require_config()
    if args.cmd == "quota":
        print(json.dumps(api("GET", f"{IG_ID}/content_publishing_limit",
                             {"fields": "quota_usage,config"}), indent=2))
    elif args.cmd == "refresh-token":
        # Só funciona com token de longa duração ainda válido (graph.instagram.com).
        url = ("https://graph.instagram.com/refresh_access_token?"
               + urllib.parse.urlencode(
                   {"grant_type": "ig_refresh_token", "access_token": TOKEN}))
        with urllib.request.urlopen(url, timeout=60) as resp:
            data = json.loads(resp.read().decode())
        days = data.get("expires_in", 0) // 86400
        print(f"Novo token válido por ~{days} dias. Atualize INSTAGRAM_ACCESS_TOKEN no .env:")
        print(data["access_token"])
    else:
        media_id = PUBLISHERS[args.cmd](args)
        print(f"Publicado! media_id={media_id}")


if __name__ == "__main__":
    main()
