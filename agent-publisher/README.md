# Coordenador e aprovação WhatsApp do IBLE

O fluxo começa com uma solicitação de aprovação no WhatsApp. A prévia é enviada ao chat configurado e somente JIDs autorizados podem responder com o código recebido. O coordenador exige esse código e confere o arquivo, canais e legenda antes de publicar.

## Exemplo

```powershell
cd ..\agent-whatsapp
docker compose exec agent-approval python3 agent-publisher/approval.py request --file-id FILE_ID --channels whatsapp instagram-story --caption "Paz do Senhor! Venha participar conosco."
```

O responsável responde `APROVAR CODIGO` ou `REJEITAR CODIGO` no chat/grupo de aprovação. O código expira em 24 horas. Canais disponíveis nesta integração: `whatsapp` e `instagram-story`. O WhatsApp exige legenda; o Story não recebe legenda.

## Regra de arquivamento

- falha em qualquer canal: o arquivo fica na pasta de entrada;
- sucesso em todos os canais selecionados: o arquivo vai para `JÁ USADAS`;
- canal já marcado como publicado: o coordenador não o envia de novo;
- estado `publishing` ou `needs_review` após interrupção/erro: exige conferência manual antes de criar um novo pedido de aprovação.

O coordenador não pode ser chamado sem `--approval-code` e valida o pedido persistido em `state/approvals.sqlite3`. Não chame `publish.py` diretamente; use `approval.py request`.

O token do Drive precisa estar autorizado com o escopo `https://www.googleapis.com/auth/drive`. IDs de pasta ficam em `agent-drive/.env`. O estado local fica em `state/publications.json` e não deve ser enviado ao Git.

