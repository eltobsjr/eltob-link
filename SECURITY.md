# Segurança

O Eltob Link lê notificações e mensagens do celular e, se ligado, deixa o celular controlar o PC e abrir terminais. Falha aqui é séria.

## Como avisar

Use **Security → Report a vulnerability** neste repositório do GitHub (aviso privado). Não abra issue pública com os detalhes.

É um projeto pessoal, sem prazo garantido de resposta. Só a versão mais recente do `main` recebe correção.

## O que esperar do projeto

- Tela do PC (com a segunda tela), controle de jogo e terminal vêm desligados; desligados, nada escuta.
- O terminal executa comandos com a sua conta, mesmo com o PC bloqueado; no app ele pede digital ou PIN.
- Só entra o certificado de um aparelho pareado no KDE Connect.
- Não exponha as portas na internet. Fora de casa, use uma VPN.

Detalhes em [docs/TELA-DO-PC.md](docs/TELA-DO-PC.md), [docs/TERMINAL.md](docs/TERMINAL.md) e [docs/CONTROLE-E-SEGUNDA-TELA.md](docs/CONTROLE-E-SEGUNDA-TELA.md).
