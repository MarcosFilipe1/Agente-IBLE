# Camada WhatsApp do Agente IBLE

Esta pasta contém a infraestrutura e o publicador do WhatsApp.

## Arquitetura

```text
Agente IBLE
    ↓ HTTP
Evolution API
    ↓ WhatsApp Web/Baileys
Grupo da igreja
```

Serviços:

- `evolution-api`: gateway WhatsApp;
- `postgres`: persistência das instâncias e histórico;
- `redis`: cache e estado operacional;
- `send.py`: adaptador do IBLE para envio de texto e mídia.

## Preparação

No PowerShell, dentro desta pasta:

```powershell
Copy-Item .env.example .env
```

Depois edite `.env` e altere, no mínimo:

- `POSTGRES_PASSWORD`;
- `DATABASE_CONNECTION_URI`, usando a mesma senha do PostgreSQL;
- `AUTHENTICATION_API_KEY`;
- `EVOLUTION_INSTANCE`;
- `WHATSAPP_GROUP_JID`, depois que o grupo for identificado.

O arquivo `.env` contém segredos e não deve ser commitado.

## Subir a infraestrutura

```powershell
docker compose up -d
docker compose ps
docker compose logs -f evolution-api
```

A API ficará disponível em `http://localhost:8080` por padrão. A documentação interativa fica em `/docs` enquanto `SERVER_DISABLE_DOCS=false`.

## Conectar o WhatsApp

1. Criar uma instância com o nome configurado em `EVOLUTION_INSTANCE`.
2. Solicitar o QR Code pela API ou pelo Manager.
3. Ler o QR Code com o WhatsApp do número da igreja.
4. Aguardar o estado `open`/conectado.
5. Listar os grupos e identificar o JID do grupo da igreja.
6. Preencher `WHATSAPP_GROUP_JID` no `.env` do publicador.

O número deve ser dedicado ao IBLE e, se possível, administrador do grupo de avisos.

## Publicador IBLE

O publicador aceita somente ações explícitas de saída:

```powershell
python .\send.py groups
python .\send.py text --text "Aviso de teste" --dry-run
python .\send.py text --text "Aviso de teste"
python .\send.py media --file C:\caminho\aviso.jpg --caption "Confira o comunicado"
```

Por padrão, o destino é `WHATSAPP_GROUP_JID`. O publicador não possui comando de resposta, não consome mensagens recebidas e não deve ser usado como chatbot.

## Aprovação pelo WhatsApp

O fluxo de aprovação é uma exceção restrita: o serviço recebe `MESSAGES_UPSERT`, mas só considera comandos exatos enviados no chat/grupo de aprovação configurado. Mensagens comuns e mensagens enviadas pelo próprio número são ignoradas.

Configure no `.env`:

- `WHATSAPP_APPROVAL_JID`: conversa ou grupo que recebe as prévias;
- `WHATSAPP_APPROVER_JIDS`: opcional; JIDs exatos permitidos, separados por vírgula. Se vazio e `WHATSAPP_APPROVAL_JID` for um grupo, qualquer membro desse grupo pode decidir;
- `APPROVAL_WEBHOOK_TOKEN`: token aleatório de 64 caracteres.

Depois de subir o Compose, crie um pedido:

```powershell
docker compose exec agent-approval python3 agent-publisher/approval.py request --file-id ID_DO_ARQUIVO --channels whatsapp instagram-story --caption "Legenda para revisão"
```

O serviço envia a mídia e um código para o chat de aprovação. Um responsável responde `APROVAR CODIGO` ou `REJEITAR CODIGO`. No grupo Diretores, qualquer membro pode decidir, a menos que `WHATSAPP_APPROVER_JIDS` seja preenchido para restringir a lista. O código expira em 24 horas. A publicação só começa depois de uma aprovação autorizada; uma falha fica em revisão manual e não é repetida automaticamente.

O webhook fica somente na rede Docker interna. A URL global configurada no Compose inclui o token secreto e recebe apenas `MESSAGES_UPSERT` para este fluxo.

Se a instância Evolution já existir antes dessa configuração, atualize o webhook da própria instância no Manager/API para apontar à URL interna e habilite `MESSAGES_UPSERT`; a documentação da Evolution descreve que as configurações globais são aplicadas quando a instância é criada ([webhooks](https://github.com/evolution-foundation/evolution-docs/blob/main/docs/02-Configuration/Webhooks.md)).

## Segurança operacional

- não registrar tokens ou chaves nos logs;
- não permitir destino arbitrário em produção sem aprovação;
- manter uma trava contra duplicidade;
- limitar tentativas de reenvio;
- pausar o envio se a instância perder conexão;
- validar o grupo antes do primeiro envio real;
- usar `--dry-run` para validar configuração sem enviar.

## Observação de versão

O compose usa a imagem `latest` apenas para a fase inicial de montagem. Depois do primeiro teste, devemos fixar uma versão conhecida e registrar a versão validada no projeto para evitar mudanças inesperadas.

