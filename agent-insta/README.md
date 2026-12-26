# Instagram Poster — starter (sua própria integração)

Kit mínimo, sem dependências, para publicar automaticamente numa conta
profissional do Instagram pela API oficial da Meta. Tem a mesma lógica em
**Python** e **Node.js** — use a que preferir.

## Antes de rodar

1. Crie o app em Meta for Developers → caso de uso
   **Manage messaging & content on Instagram**.
2. Peça as permissões `instagram_business_basic` e
   `instagram_business_content_publish`.
3. Adicione sua conta (@filipee.11) como testadora, aceite o convite no
   Instagram e gere o token no painel. Para a sua própria conta, isso
   dispensa a revisão da Meta (Standard Access).
4. Copie `.env.example` para `.env` e preencha. **Nunca** commite o `.env`
   nem cole o token em chat/código público.
5. A mídia precisa estar numa **URL pública** (S3, Cloudflare R2, Cloudinary
   ou seu servidor): a Meta baixa o arquivo de lá. Imagem de feed: **JPEG**.
   Vídeo: MP4/MOV.

> Host e token andam juntos: Instagram Login → `graph.instagram.com`;
> Facebook/Unified Login → `graph.facebook.com`. Não misture os dois.
> Ajuste `GRAPH_HOST` no `.env` conforme o que o painel mostrar.

## Uso rápido

Python (3.10+, sem instalar nada):

```bash
# foto no feed
python3 publish.py image  --url https://seu-host/foto.jpg --caption "Olá!"

# reel
python3 publish.py reel   --url https://seu-host/video.mp4 --caption "Novo reel"

# story
python3 publish.py story  --url https://seu-host/foto.jpg

# carrossel (2 a 10 itens; misture .jpg e .mp4)
python3 publish.py carousel --urls https://a/1.jpg https://a/2.jpg --caption "Arrasta →"

# conferir quota de publicação e validade do token
python3 publish.py quota
python3 publish.py refresh-token   # renova token de longa duração (60 dias)
```

Node.js (18+, sem instalar nada):

```bash
node publish.mjs image --url https://seu-host/foto.jpg --caption "Olá!"
node publish.mjs reel  --url https://seu-host/video.mp4 --caption "Novo reel"
```

## Agendar posts

`posts.example.json` mostra a fila. Copie para `posts.json`, edite os itens
com `scheduled_at` (ISO 8601 com fuso, ex. `2026-12-21T09:00:00-03:00`) e rode
o runner a cada minuto (cron, systemd timer, etc.):

```bash
python3 run_queue.py          # publica o que venceu e marca status no posts.json
```

```cron
* * * * * cd /caminho/instagram-poster-starter && /usr/bin/python3 run_queue.py >> queue.log 2>&1
```

O runner grava `status`, `media_id` e `published_at` de volta no arquivo e
nunca republica um item já marcado como `published` — importante se uma
chamada der timeout depois de a Meta já ter publicado.

## Como funciona (o fluxo da Meta)

1. `POST /{ig-user-id}/media` cria o **contêiner** com a URL da mídia.
2. `GET /{container-id}?fields=status_code` até virar `FINISHED`
   (segundos para foto, ~1 min para vídeo). Contêiner expira em 24h.
3. `POST /{ig-user-id}/media_publish` com `creation_id` publica de fato.

## Limites e cuidados

- Conta precisa ser **profissional** (Comercial ou Criador).
- Limite de posts via API por 24h (a doc da Meta cita 50–100 conforme a
  página); confira com `python3 publish.py quota`.
- Token de longa duração dura ~60 dias e só renova **antes** de expirar
  (e depois de 24h de idade). Rode `refresh-token` semanalmente, por exemplo.
- Para publicar em contas de outras pessoas: app em modo Live, verificação
  da empresa e revisão da Meta (Advanced Access).
