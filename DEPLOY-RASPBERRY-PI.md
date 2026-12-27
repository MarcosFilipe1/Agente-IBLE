# Implantação do Agente IBLE no Raspberry Pi 4

## Hardware e sistema

- Raspberry Pi 4 com 4 GB de RAM.
- Raspberry Pi OS Lite de 64 bits. Confirme com `uname -m`; o esperado é `aarch64`.
- Os 32 GB servem para uma instalação inicial enxuta, mas o banco, a sessão do WhatsApp e as imagens Docker ocupam espaço com o tempo. Para operação contínua, prefira um SSD USB 3.0 e mantenha nele os dados do Docker.
- Use Ethernet quando possível, fonte estável, horário automático e reserva de IP no roteador.

A imagem atual da Evolution API publica variante `linux/arm64`, compatível com o Pi OS de 64 bits. Consulte a arquitetura da tag escolhida antes de atualizá-la; não atualize `latest` sem validar.

## Componentes no Pi

- Docker Compose: Evolution API, PostgreSQL e Redis, usando `agent-whatsapp/docker-compose.yml`.
- Node.js 20 ou superior: conector do Google Drive.
- Python 3.10 ou superior: coordenador de publicações e adaptadores do IBLE.
- Instagram: usa a API da Meta; o Pi não precisa manter navegador aberto.

## Preparar o Raspberry Pi

Instale Raspberry Pi OS Lite (64-bit), habilite SSH e acesse o Pi. Confira arquitetura, espaço e recursos:

```bash
uname -m
free -h
df -h /
```

Instale Docker Engine e o plugin Compose seguindo a documentação oficial para o sistema instalado. Depois confirme:

```bash
docker version
docker compose version
```

Instale Node.js 20+ e Python 3.10+ pelo método apropriado à versão do Pi OS. Confirme:

```bash
node --version
python3 --version
```

## Levar o projeto ao Pi

Copie o projeto para uma pasta dedicada, por exemplo `~/Agente-ible`. Não copie `.env` por um repositório público nem cole credenciais no terminal compartilhado. Transfira os arquivos de configuração por SSH seguro e ajuste permissões:

```bash
chmod 600 agent-drive/.env agent-whatsapp/.env agent-insta/.env
```

Configure os `.env` no Pi com as credenciais existentes, sem alterar seus valores:

- `agent-drive/.env`: Client ID, Client Secret, refresh token e IDs das pastas.
- `agent-whatsapp/.env`: chave Evolution, dados do PostgreSQL, instância e JID do grupo.
- `agent-insta/.env`: token de acesso, ID da conta e host/version da API já configurados.

No `agent-whatsapp/.env`, use `EVOLUTION_API_URL=http://127.0.0.1:8080` para o publicador local. Não configure encaminhamento da porta 8080 no roteador para a internet.

Instale as dependências do Drive:

```bash
cd ~/Agente-ible/agent-drive
npm ci
npm run drive:list
```

Se o token de Drive não estiver disponível no Pi, execute `npm run drive:auth` nele e autorize a conta dedicada. O fluxo OAuth abre uma URL; a porta de retorno precisa continuar acessível no próprio Pi durante a autorização.

## Subir WhatsApp e banco

```bash
cd ~/Agente-ible/agent-whatsapp
docker compose config
docker compose up -d
docker compose ps
```

Confira o estado e os logs:

```bash
docker compose logs --tail=100 evolution-api
```

O mesmo Compose inicia o listener de aprovação WhatsApp. Antes disso, configure o JID de `Diretores` em `WHATSAPP_APPROVAL_JID` e um `APPROVAL_WEBHOOK_TOKEN` aleatório no `.env` de `agent-whatsapp/`. `WHATSAPP_APPROVER_JIDS` é opcional: vazio permite decisões de membros do grupo; preenchido restringe a lista aos JIDs informados. A URL do webhook usa o mesmo token.

Se a instância WhatsApp já foi criada, atualize o webhook dela no Manager/API e habilite `MESSAGES_UPSERT`. As configurações globais da Evolution são aplicadas quando a instância é criada ([documentação de webhooks](https://github.com/evolution-foundation/evolution-docs/blob/main/docs/02-Configuration/Webhooks.md)).

Depois confirme no Manager/API que a instância está `open`. Os volumes nomeados preservam sessão e banco após reiniciar containers. Faça backup periódico dos volumes e dos `.env`, guardando-os fora do cartão/SSD do Pi.

## Solicitar aprovação e publicar

O listener recebe comandos do WhatsApp e dispara o coordenador somente depois de uma decisão autorizada. Para enviar uma prévia para aprovação:

```bash
cd ~/Agente-ible/agent-whatsapp
docker compose exec agent-approval python3 agent-publisher/approval.py request --file-id ID_DO_ARQUIVO --channels whatsapp instagram-story --caption "Legenda para revisão"
```

O responsável responde `APROVAR CODIGO` ou `REJEITAR CODIGO` no chat/grupo configurado. O serviço registra as decisões em `agent-publisher/state/approvals.sqlite3` e chama `publish.py` apenas após aprovação. O coordenador ainda não monitora o Drive em segundo plano.

Os estados ficam em `agent-publisher/state/approvals.sqlite3` e `publications.json`. Preserve esse diretório nos backups.

## Pendência antes de automatizar Instagram a partir do Drive

A API da Meta precisa conseguir baixar a mídia por uma URL pública HTTPS. Um arquivo privado do Drive não atende a esse requisito. O coordenador atual monta uma URL de download do Drive; antes de depender da publicação automática no Instagram, valide que a Meta consegue buscar a mídia ou configure o staging HTTPS previsto no plano (por exemplo, bucket privado com URL temporária assinada). A publicação no WhatsApp e o arquivamento no Drive não dependem desse staging.

## Acesso e manutenção

- Restrinja SSH e o Manager à rede local ou use VPN; não exponha portas do Pi no roteador.
- Não versionar `.env`, tokens, dumps do banco ou estado de publicação.
- Acompanhe espaço e RAM com `df -h` e `free -h`; limite logs e retenção do PostgreSQL conforme a operação crescer.
- Antes de atualizar imagens, registre a versão atual e confirme suporte ARM64. Faça backup antes de qualquer atualização de Evolution/PostgreSQL.

## Fontes de instalação

- [Docker Engine para Raspberry Pi OS](https://docs.docker.com/engine/install/raspberry-pi-os/)
- [Imagem Evolution API no Docker Hub](https://hub.docker.com/r/evoapicloud/evolution-api/tags)

