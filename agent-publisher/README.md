# Coordenador de publicação IBLE

Este comando recebe uma publicação já aprovada, executa os canais escolhidos e arquiva o arquivo no Drive somente quando todos os canais terminarem com sucesso.

## Exemplo

```powershell
python .\publish.py --file-id FILE_ID --channels whatsapp instagram-story --caption "Paz do Senhor! Venha participar conosco."
```

Canais disponíveis: `whatsapp` e `instagram-story`. O WhatsApp exige legenda. O Story usa a URL pública de download do Drive e não recebe legenda.

## Regra de arquivamento

- falha em qualquer canal: o arquivo fica na pasta de entrada;
- sucesso em todos os canais selecionados: o arquivo vai para `JÁ USADAS`;
- canal já marcado como publicado: o coordenador não o envia de novo;
- estado `publishing` ou `needs_review` após interrupção/erro: exige conferência manual; use `--retry-channel whatsapp` ou `--retry-channel instagram-story` somente depois de confirmar que aquele canal não publicou.

O token do Drive precisa estar autorizado com o escopo `https://www.googleapis.com/auth/drive`. IDs de pasta ficam em `agent-drive/.env`. O estado local fica em `state/publications.json` e não deve ser enviado ao Git.
