# Segurança

Conferência em 22/12/2026. É um programa local: não tem site, login, API nem pagamento, então a maior parte dos 33 pontos usados nos sistemas web não se aplica.

| Ponto | Status | Como está |
|---|---|---|
| Segredos no Git | ✅ | Não há chave nem senha; `.gitignore` cobre `.env`, vídeos e o banco. A senha do banco só vem de `DATABASE_URL` |
| Imagem de pessoas | ✅ | Os quadros ficam só na memória: nada é gravado nem enviado. O histórico guarda data, cargo, situação e EPIs que faltaram, sem nome |
| SQL injection | ✅ | Só consultas montadas pelo SQLAlchemy, com teste de texto malicioso |
| Falha do banco | ✅ | O motivo vai para o terminal; a tela só avisa e a conferência continua |
| Acesso ao histórico | ⚠️ | Não há login: quem usa o computador vê o histórico |
| Registro incompleto | ⚠️ | Pessoa sem nenhum EPI não é percebida; a tecla R registra na hora |
| Envio de dados pela biblioteca | 🔧 | A estatística de uso da Ultralytics é desligada ao iniciar |
| Arquivo do modelo | ⚠️ | Um `.pt` pode executar código ao abrir. Ele não vem no repositório; use só um de origem conhecida |
| Liberação indevida | 🔧 | O painel mostrava "ACESSO LIBERADO" com EPI visto em um único quadro. Agora mostra "CONFERINDO..." até confirmar, e um EPI que some por mais de 1 segundo deixa de valer, mesmo em computador lento |
| Validação da entrada | ✅ | Cargo só da lista; câmera ou vídeo que não abre, ou câmera que cai, volta ao menu com aviso |
| Dependências | ⚠️ | Rode `pip-audit -r requirements.txt` antes de cada versão |
| Demais pontos (XSS, CSRF, IDOR, CORS, cookies, upload, OTP, cupom, preço...) | ➖ | Não há navegador nem servidor |
