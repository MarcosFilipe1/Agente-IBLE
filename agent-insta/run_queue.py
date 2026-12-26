#!/usr/bin/env python3
"""Publica os posts vencidos de posts.json. Rode a cada minuto via cron.

Cada item: {"id", "type": image|reel|story|carousel, "media_url" ou
"media_urls", "caption", "scheduled_at" (ISO 8601 com fuso), "status"}.
Itens já "published" nunca são republicados.
"""
import json
from datetime import datetime, timezone
from pathlib import Path

import publish as ig

QUEUE = Path(__file__).with_name("posts.json")


def main() -> None:
    ig.require_config()
    if not QUEUE.exists():
        raise SystemExit("posts.json não encontrado — copie de posts.example.json e edite.")
    posts = json.loads(QUEUE.read_text(encoding="utf-8"))
    now = datetime.now(timezone.utc)
    changed = False
    for post in posts:
        if post.get("status") != "pending":
            continue
        when = datetime.fromisoformat(post["scheduled_at"])
        if when.tzinfo is None:
            raise SystemExit(f"{post['id']}: scheduled_at precisa de fuso (ex. -03:00).")
        if when > now:
            continue
        try:
            kind = post["type"]
            if kind == "carousel":
                media_id = ig.publish_carousel(post["media_urls"], post.get("caption", ""))
            elif kind == "image":
                media_id = ig.publish_image(post["media_url"], post.get("caption", ""))
            elif kind == "reel":
                media_id = ig.publish_reel(post["media_url"], post.get("caption", ""))
            elif kind == "story":
                media_id = ig.publish_story(post["media_url"])
            else:
                raise ValueError(f"type desconhecido: {kind}")
            post.update(status="published", media_id=media_id,
                        published_at=now.isoformat())
            print(f"{post['id']}: publicado (media_id={media_id})")
        except SystemExit as exc:  # erro da Meta/config: marca e segue a fila
            post.update(status="error", error=str(exc))
            print(f"{post['id']}: ERRO — {exc}")
        changed = True
    if changed:
        QUEUE.write_text(json.dumps(posts, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
