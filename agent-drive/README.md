# Conector Google Drive do IBLE

Conector da conta Google dedicada do IBLE. Lê e baixa artes da pasta de entrada e, depois que todos os canais selecionados confirmarem a publicação, move o arquivo para a pasta `JÁ USADAS`.

## Escopo OAuth

O conector usa o projeto Google Cloud `Agente IBLE - Drive` e solicita `https://www.googleapis.com/auth/drive` para mover arquivos entre as pastas compartilhadas. Use somente a conta dedicada do IBLE; não autorize uma conta pessoal.

Compartilhe com essa conta apenas a pasta de entrada e a pasta `JÁ USADAS`, com permissão de editor. O escopo OAuth permite editar arquivos acessíveis à conta dedicada, por isso essa conta deve continuar reservada ao agente.

## Configuração

1. Configure `agent-drive/.env` com o Client ID e o Client Secret do projeto IBLE.
2. Preencha `DRIVE_FOLDER_ID` com a pasta de entrada e `DRIVE_USED_FOLDER_ID` com o ID da pasta `JÁ USADAS`.
3. Instale dependências com `npm install`.
4. Rode `npm run drive:auth` e autorize a conta dedicada do IBLE. O refresh token fica no `.env`, que é ignorado pelo Git.

## Comandos

```powershell
npm run drive:list
npm run drive:find -- Natal
npm run drive:download -- FILE_ID
npm run drive:archive -- FILE_ID
```

`drive:archive` é idempotente: se o arquivo já estiver em `JÁ USADAS`, informa isso e não cria uma movimentação adicional. O fluxo só deve chamar esse comando depois que WhatsApp e Instagram tiverem confirmado sucesso. Se um canal falhar, mantenha o arquivo na pasta de entrada.

Downloads ficam em `downloads/`, que é ignorada pelo Git. Se o arquivo local já existir, o download para em vez de sobrescrevê-lo.
