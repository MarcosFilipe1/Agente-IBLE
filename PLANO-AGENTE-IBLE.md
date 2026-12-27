# Plano do Agente IBLE

## 1. Ideia central

O Agente IBLE será o canal automatizado de comunicação da igreja e usará o WhatsApp para aprovar publicações.

Ele deverá:

- buscar imagens, vídeos e informações no Google Drive;
- criar ou organizar as legendas dos comunicados;
- publicar os conteúdos no grupo da igreja no WhatsApp;
- publicar os conteúdos no Instagram (feed, reels, carrossel e stories);
- controlar datas, horários e status de cada publicação;
- ignorar conversas, comentários e directs que não sejam comandos de aprovação enviados por responsáveis autorizados.

O agente terá função exclusivamente de publicação e aprovação editorial. Mensagens recebidas serão ignoradas, exceto comandos explícitos de aprovação ou rejeição associados a uma prévia pendente e enviados por um JID autorizado.

## 2. Estratégia técnica

O projeto usa uma abordagem híbrida: **API oficial da Meta** para o Instagram (já configurada em `agent-insta/`) e **Evolution API** para o WhatsApp, já que a WhatsApp Cloud API oficial não permite publicar em grupos pré-existentes criados no app.

### WhatsApp

Usar a Evolution API (v2) com conexão baseada no WhatsApp Web/Baileys.

Responsabilidades:

- conectar um número dedicado da igreja por QR Code ou código de pareamento;
- identificar o grupo de destino pelo seu JID (`...@g.us`);
- enviar texto, imagem ou vídeo com legenda;
- acompanhar o status do envio;
- informar falhas e quedas de sessão por webhook;
- reconectar quando a sessão cair.

Cuidados obrigatórios:

- usar um **chip dedicado** (ex.: *Comunicação IBLE*), evitando o número principal da secretaria ou pastoral por causa do risco de bloqueio em integrações não oficiais;
- se o destino for um **grupo de avisos de Comunidade**, garantir que o número seja administrador do grupo;
- manter o identificador do grupo armazenado em variáveis de ambiente seguras, nunca fixo no código.

### Instagram

Usar a **API oficial da Meta** (`graph.facebook.com`), já configurada no módulo `agent-insta/`.

Responsabilidades:

- publicar fotos no feed (`image`), vídeos/reels (`reel`), carrosséis de 2 a 10 itens (`carousel`) e stories de imagem ou vídeo (`story`);
- executar o fluxo oficial em 3 etapas: criar contêiner (`POST /{ig-user-id}/media`), aguardar processamento (`status_code=FINISHED`) e publicar (`POST /{ig-user-id}/media_publish`);
- registrar o `media_id` oficial retornado pela Meta como evidência da publicação;
- monitorar a quota diária (`/{ig-user-id}/content_publishing_limit`) e a validade do token de acesso;
- parar e alertar o administrador em caso de erro da API, token expirado ou mídia fora do padrão.

Requisitos técnicos da API oficial:

- **URL pública HTTPS para mídias:** a Meta baixa o arquivo diretamente de uma URL pública. Arquivos privados do Google Drive precisam passar por uma camada de hospedagem pública temporária (ex.: Cloudflare R2, S3, Cloudinary ou endpoint HTTPS público do próprio servidor);
- **Formatos aceitos:** fotos de feed em **JPEG** (converter PNG automaticamente se necessário) e vídeos em **MP4/MOV (H.264 + AAC)**;
- **Stories sem campo de legenda:** a API de Stories não possui legenda separada; textos de Story devem constar na própria arte;
- **Gestão de token (`graph.facebook.com`):** confirmar se o token atual é permanente (System User / Page Token) ou de 60 dias e automatizar o alerta/renovação compatível com `graph.facebook.com`.

## 3. Agentes do projeto

Os agentes começam como módulos do mesmo sistema. Não é necessário criar vários servidores independentes na primeira versão.

### Agente de busca

Procura no Google Drive os materiais colocados em `01_A_Publicar/`.

Deve identificar:

- arquivos de mídia separados por formato (feed/carrossel e story);
- nome do comunicado;
- data e horário do **evento** (quando houver);
- data e horário planejados para **publicação** (sempre com fuso `-03:00`);
- canais de destino;
- texto-base ou legenda existente (a partir de `info.txt`, Google Doc ou planilha editorial).

### Agente de criação

Prepara o pacote de conteúdo (via templates padronizados e/ou API de LLM):

- título;
- legenda para WhatsApp;
- legenda para Instagram (aplicável apenas a feed, reel e carrossel);
- mídias específicas por canal/proporção (feed `4:5` ou `1:1`; story `9:16`);
- hashtags, se aplicável;
- data e horário de publicação em ISO 8601 com fuso horário (`America/Sao_Paulo`).

Exemplo de pacote:

```json
{
  "id": "publicacao-001",
  "titulo": "Culto Especial de Natal",
  "legenda_whatsapp": "Venha celebrar conosco neste domingo às 19h!",
  "legenda_instagram": "Culto Especial de Natal. Participe conosco neste domingo às 19h!",
  "tipo_instagram_feed": "image",
  "midia_feed": "https://media.igreja.org/staging/publicacao-001-feed.jpg",
  "midia_story": "https://media.igreja.org/staging/publicacao-001-story.jpg",
  "canais": ["whatsapp", "instagram_feed", "instagram_story"],
  "data_publicacao": "2026-12-20T18:00:00-03:00",
  "status": "aguardando_aprovacao"
}
```

### Agente de organização

Controla o ciclo de vida da publicação:

```text
Encontrado no Drive
        ↓
Rascunho criado (arte + legendas + mídias validadas)
        ↓
Aguardando aprovação (WhatsApp; JIDs autorizados)
        ↓
Aprovado
        ↓
Agendado
        ↓
Publicando
        ↓
Publicado
```

Em caso de falha:

```text
Publicando → Erro → Aguardando correção
```

Esse agente também deve impedir:

- publicação duplicada (trava de idempotência antes da chamada externa);
- publicação sem aprovação final recebida pelo WhatsApp de aprovadores autorizados;
- arquivo inexistente, corrompido ou fora do formato/codec aceito;
- canal não configurado;
- publicação fora do horário permitido;
- repetição automática sem limite;
- agendamento sem fuso horário explícito.

### Agente de publicação

Recebe somente conteúdos aprovados, disponibiliza a mídia na URL pública HTTPS (quando houver Instagram nos canais) e chama o publicador correto:

- Evolution API para WhatsApp;
- `agent-insta/` (API oficial da Meta) para Instagram.

Exemplo de tarefa para o Instagram Story:

```json
{
  "publicacao_id": "publicacao-001",
  "tipo": "story",
  "media_url": "https://media.igreja.org/staging/publicacao-001-story.jpg"
}
```

Exemplo de tarefa para o Instagram Feed:

```json
{
  "publicacao_id": "publicacao-001",
  "tipo": "image",
  "media_url": "https://media.igreja.org/staging/publicacao-001-feed.jpg",
  "caption": "Culto Especial de Natal. Participe conosco neste domingo às 19h!"
}
```

## 4. Organização do Google Drive

### Conta dedicada do IBLE

O acesso será feito por uma conta Google/Gmail criada exclusivamente para o agente IBLE. Compartilhe somente as pastas de entrada e `JÁ USADAS` com essa conta, com permissão de editor, necessária para arquivar artes após a publicação. O agente não terá acesso ao Drive pessoal de nenhum membro.

**Status:** conta dedicada e projeto OAuth próprio configurados. O escopo de edição foi adicionado ao projeto; falta reautorizar o conector local para ativar o arquivamento automático.

- usar autenticação OAuth da conta dedicada e guardar refresh token/credenciais em segredo no servidor;
- solicitar o escopo de Drive necessário para ler, baixar e mover apenas os arquivos compartilhados com a conta dedicada;
- manter recuperação da conta sob responsabilidade da igreja;
- testar a leitura apenas na pasta compartilhada antes de habilitar o fluxo automático.

Estrutura recomendada:

```text
IBLE/
├── WHATSAPP/                 (entrada de artes para o grupo)
├── INSTAGRAM/                (entrada de artes para Instagram)
└── JÁ USADAS/                (destino após sucesso nos canais escolhidos)
```

Regras claras de aprovação (sem dupla aprovação ambígua):

- colocar a subpasta em `01_A_Publicar/` indica apenas que a **arte está pronta** para o agente preparar o rascunho;
- a **aprovação final** (revisão da arte, legendas, canais e horário) acontece no chat/grupo de aprovação do WhatsApp antes de qualquer disparo; somente JIDs autorizados podem aprovar ou rejeitar;
- opcionalmente, uma planilha no Google Sheets pode atuar como calendário editorial apontando para as pastas/arquivos;
- após a publicação concluída em todos os canais selecionados, o arquivo é movido para `JÁ USADAS/`;
- compartilhar apenas as pastas necessárias com a conta dedicada do agente; o agente não acessará o Drive pessoal completo de membros.

## 5. Fluxo operacional

```text
Subpasta com arte e info colocada em 01_A_Publicar/
                      ↓
         Agente encontra o material
                      ↓
   Agente valida mídias e cria/organiza legendas
                      ↓
       Responsável aprova pelo WhatsApp
                      ↓
           Publicação entra na fila
                      ↓
  Mídia é enviada ao storage HTTPS público (p/ IG)
                      ↓
     WhatsApp e/ou Instagram são acionados
                      ↓
  Sistema confirma resultado (message_id / media_id)
                      ↓
    Publicação é registrada e movida para JÁ USADAS/
```

`agent-publisher/publish.py` coordena uma publicação aprovada nos canais selecionados. Ele registra o resultado de cada canal, não repete um canal já confirmado e move o arquivo para `JÁ USADAS/` automaticamente somente quando todos os canais escolhidos retornarem sucesso. Se ocorrer interrupção ou resposta ambígua, exige conferência antes de repetir para evitar duplicidade.

O controle humano deve existir antes do envio, especialmente durante a primeira fase do projeto.

## 6. Stack inicial sugerida

Versão inicial enxuta (adequada ao volume de comunicados da igreja, com baixa sobrecarga de manutenção):

```text
Docker Compose (TZ=America/Sao_Paulo)
├── App Agente IBLE (API + Agendador + Webhook de aprovação WhatsApp + Módulo agent-insta)
├── Evolution API (WhatsApp)
├── PostgreSQL (registros, fila, logs e status por canal)
└── Storage público HTTPS (Cloudflare R2, S3, Cloudinary ou endpoint público do servidor)
```

Evolução opcional (apenas se o volume ou a concorrência crescerem):

- Redis + workers dedicados (WhatsApp e Instagram separados);
- n8n para automações auxiliares;
- stack dedicada de monitoramento.

O sistema principal deve manter a lógica separada dos publicadores:

```text
Sistema decide o que fazer
Publicador executa o envio
```

Essa separação permite evoluir ou substituir qualquer publicador no futuro sem reconstruir os agentes de busca, criação e organização.

## 7. Banco de dados

Cada publicação deverá guardar, no mínimo:

- identificador único;
- título;
- ID da pasta/arquivos no Drive;
- URLs públicas temporárias de mídia (staging);
- legendas (WhatsApp e Instagram);
- canais selecionados e tipo de post do Instagram (`image`, `reel`, `carousel`, `story`);
- horário planejado (com fuso horário);
- status geral;
- status individual de cada canal;
- quantidade de tentativas por canal;
- data/hora efetiva do envio;
- mensagem de erro (se houver);
- evidência de publicação (`media_id` oficial do Instagram e `message_id` do WhatsApp);
- usuário responsável pela aprovação.

Exemplo de status por canal:

```text
WhatsApp: publicado (message_id=...)
Instagram Feed: publicado (media_id=...)
Instagram Story: erro (detalhe retornado pela API)
```

## 8. Regra de não resposta e aprovação WhatsApp

O Agente IBLE não deve responder ou interpretar mensagens comuns. A única exceção de entrada é o fluxo de aprovação:

- a Evolution entrega eventos `MESSAGES_UPSERT` ao listener interno;
- o listener considera mensagens somente no JID do grupo de aprovação; quando `WHATSAPP_APPROVER_JIDS` estiver preenchido, também exige que o remetente esteja nessa lista;
- os únicos comandos aceitos são `APROVAR <código>` e `REJEITAR <código>` para um pedido pendente;
- comandos fora do formato, textos comuns, mensagens de outros chats e mensagens enviadas pelo próprio número são ignorados;
- cada aprovação é vinculada à prévia, arquivo, canais e legenda, expira em 24 horas e só pode ser consumida uma vez;
- o agente envia confirmação apenas no chat/grupo de aprovação.

Fora desse fluxo, o Agente IBLE não deve:

- responder mensagens no WhatsApp;
- responder comentários no Instagram;
- responder directs;
- iniciar conversas fora do chat de aprovação;
- interpretar perguntas dos membros;
- enviar mensagens fora da fila aprovada.

Ele só poderá executar ações de saída criadas pelo fluxo de publicação após a aprovação válida no WhatsApp.

## 9. Proteções obrigatórias

- aprovação humana antes da publicação;
- trava contra duplicidade (marcar `publicando` antes da chamada e nunca republicar canal já `publicado`);
- limite de tentativas com pausa automática em falhas repetidas;
- registro completo de logs e evidências (`media_id` / `message_id`);
- monitoramento da quota diária da Meta e da validade do token do Instagram;
- alerta em **canal independente do WhatsApp** (e-mail ou Telegram/Discord) quando a sessão da Evolution cair ou a API do Instagram falhar;
- armazenamento seguro de tokens e credenciais (`.env` protegido por `.gitignore`, nunca versionado);
- botão para pausar todas as publicações (kill switch global);
- validação de formato, codec, proporção, tamanho, legenda, canal e fuso horário antes do envio.

## 10. MVP recomendado

### Fase 1 — Instagram Oficial + Storage Público (já iniciado em `agent-insta/`)

1. Validar conectividade, permissões e tipo/validade do token atual (`graph.facebook.com`).
2. Configurar o storage HTTPS público temporário para mídias.
3. Realizar publicação teste de imagem no Feed e de mídia no Story via `agent-insta/`.
4. Registrar o `media_id` retornado e testar checagem de quota.

### Fase 2 — WhatsApp via Evolution API

1. Subir a Evolution API e o PostgreSQL via Docker Compose (`TZ=America/Sao_Paulo`).
2. Conectar o número dedicado via QR Code.
3. Identificar o JID do grupo da igreja (e confirmar permissão de admin, se for Comunidade).
4. Enviar uma imagem com legenda e registrar o resultado no PostgreSQL.

### Fase 3 — Google Drive, Criação e Painel de Aprovação

1. Criar/configurar a conta Google dedicada e compartilhar somente a pasta `IBLE/` com permissão de leitura.
2. Ler subpastas de `01_A_Publicar/` (mídias + `info.txt`/planilha).
3. Gerar o pacote de publicação (validando JPEG/MP4 e proporções).
4. Enviar prévia ao chat/grupo de aprovação no WhatsApp e permitir aprovar ou rejeitar por comando autenticado.

### Fase 4 — Agendamento e Operação Contínua

1. Ativar agendador respeitando `America/Sao_Paulo` e janela de horários permitidos.
2. Persistir status por canal a cada item publicado (evitando duplicidade em caso de queda).
3. Configurar alertas independentes (e-mail ou Telegram/Discord).
4. Adicionar botão de pausa/retomada global; o coordenador atual já move para `JÁ USADAS/` depois do sucesso nos canais escolhidos.

## 11. Recursos já disponíveis

- número de telefone para o WhatsApp;
- API oficial do Instagram configurada (`graph.facebook.com`, credenciais ativas);
- kit inicial de publicação do Instagram em `agent-insta/` (suporte a `image`, `reel`, `story` e `carousel`).

## 12. Recursos ainda necessários

- servidor/VPS para manter os serviços ativos com Docker;
- storage público HTTPS para mídias da API do Instagram (ex.: Cloudflare R2, S3, Cloudinary ou domínio próprio com HTTPS);
- conta Google/Gmail dedicada ao IBLE, com acesso compartilhado somente à pasta de artes no Drive;
- estrutura oficial de pastas no Google Drive;
- JID do grupo de destino no WhatsApp (e confirmação de chip dedicado);
- chave de API de LLM (se o Agente de criação gerar legendas por IA, além de templates);
- canal independente de alertas para o administrador (e-mail ou Telegram/Discord);
- responsável pelas aprovações;
- identidade visual e textual da igreja;
- horários permitidos para publicação e política para erros/republicações.

## 13. Decisão de arquitetura

Para o primeiro ciclo do projeto:

- **API oficial da Meta (`agent-insta/`)** será o publicador do Instagram (Feed, Reels, Carrossel e Stories);
- **Evolution API** será o publicador do WhatsApp para o grupo da igreja;
- **Google Drive** será a fonte de materiais, com **staging HTTPS público** para servir mídias à Meta;
- **PostgreSQL** será o registro central de publicações, status por canal e fila inicial;
- **fuso `America/Sao_Paulo`** será obrigatório em todo agendamento;
- a **aprovação pelo WhatsApp** será obrigatória antes do disparo, limitada a JIDs autorizados e com expiração de cada pedido;
- nenhum módulo terá permissão para responder mensagens.

