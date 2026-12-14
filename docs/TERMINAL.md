# Terminal no celular

Abrir os terminais do PC pelo app do Eltob Link. As sessões são do `tmux`.

## Como usar

1. **No PC:** janela → Terminal → «Permitir no celular» (ou o cartão «O celular neste PC» no pop-up). Vem desligado e fica como você deixar.
2. **No celular:** botão «Terminal» no Início. Pede a digital ou o PIN, e de novo depois de um minuto fora do app.
3. Escolha uma sessão ou toque em «Nova sessão».

## A sessão é persistente

Fechar o app, bloquear o celular, perder o sinal ou desligar o ajuste não encerra nada: o que estava rodando continua no PC. É de propósito, porque a conexão do celular cai o tempo todo e um comando demorado morreria no meio.

A sessão acaba com `exit`, com «Encerrar», ao reiniciar o PC ou ao sair da sessão do GNOME (o `tmux` roda num escopo do usuário).

## Todos os terminais

Janela → Terminal → «Todos os terminais». Com ele ligado, cada terminal **novo** do PC (Ptyxis, VS Code e outros que usem zsh ou bash) já abre dentro do `tmux`, como `pc-1`, `pc-2`, e aparece no celular.

- **Os que já estavam abertos não entram:** o Linux não deixa compartilhar a tela deles. Feche e abra de novo.
- **Fechar a janela encerra a sessão**, como antes. Com o celular dentro dela, só quando ele sair.
- Para isso, um trecho marcado vai no começo do `~/.zshrc` e do `~/.bashrc` (se existirem); desligar o tira. SSH, console, scripts e `fish` ficam de fora. Se o `tmux` falhar, o shell abre normal.
- **O que muda no terminal do PC:** a rolagem e a seleção passam a ser do `tmux`. Selecionar com o mouse copia (com o `wl-copy` instalado); Shift+arrastar usa a seleção do próprio terminal. O aviso de «há um processo rodando» ao fechar a aba pode não aparecer.

## Ver no PC

- **Dentro da janela:** Terminal → clique na sessão («Nova sessão» também abre ali; «Abrir separado» leva para fora). Copiar e colar: Ctrl+Shift+C e Ctrl+Shift+V. Precisa do `vte291-gtk4`.
- **Separado:** o botão ao lado, ou «Abrir separado» na vista embutida. Abre no terminal do sistema.
- **Pelo terminal:** `tmux attach -t celular-1`.

É a mesma sessão nos dois: o que se digita num lado aparece no outro, e o tamanho pode se ajustar a quem está digitando.

- **Levar para o celular:** só aparece o que está no `tmux`. Ligue «Todos os terminais», ou comece com `tmux new -s nome`.
- **Barra:** Esc, Tab, Ctrl e Alt (valem para a próxima tecla), setas, `|` `/` `-` e Colar. Tocar no terminal abre o teclado; pinça muda o tamanho da letra; segurar seleciona e copia.
- **Rolagem:** arrastar com o dedo funciona nas sessões criadas pelo Eltob Link (`mouse on` só nelas). Nas que você criou à mão, ligue `set -g mouse on` no seu `~/.tmux.conf` se quiser.

## Como funciona

```
app (TerminalActivity) ── TLS, porta 1763 ── remote/link-terminal ── pseudoterminal ── tmux attach
                                              ▲
                                   eltob-linkd liga e desliga (propriedade D-Bus `Terminal`)
```

| Peça | Arquivo |
|---|---|
| Sessões do tmux, validação e trecho do shell | `remote/terminal_lib.py` |
| Abrir um terminal do PC no tmux | `remote/link-shell` |
| Terminal dentro da janela | `app/link_app/terminal.py` |
| Servidor | `remote/link-terminal` |
| Conexão e telas no app | `android/.../ui/eltob/TerminalLink.kt`, `TerminalActivity.kt` |
| Emulador de terminal | `android/src/main/java/com/termux/` (Termux v0.118.3, Apache 2.0; `TerminalSession` trocada para ler da rede) |

Mensagens no formato da Tela do PC (`[tipo][tamanho][conteúdo]`): `I` pedido em JSON (`list`, `new`, `kill`, `attach`, `resize`), `D` bytes do terminal nos dois sentidos, `C` resposta, `E` erro. Cada conexão faz um pedido; `attach` fica aberta.

O servidor do `tmux` é criado em um escopo próprio do systemd, para não morrer quando o `eltob-linkd` reinicia.

## Segurança

Quem passa daqui executa comandos como você.

- Desligado de fábrica, separado da «Tela e 2ª tela»; desligado, nada escuta.
- Só o certificado de um aparelho pareado no KDE Connect passa.
- **Funciona com o PC bloqueado.** A digital protege o app no celular; no PC, a barreira é o pareamento e o ajuste.
- Fora de casa, use o Tailscale; não abra a porta no roteador.

## A confirmar em aparelho

- [ ] Digital e PIN
- [ ] Criar, abrir, trocar e encerrar sessões
- [ ] Teclado, acentos, Ctrl+C, setas, colar
- [ ] Rolagem, pinça e seleção
- [ ] Girar a tela e abrir/fechar o teclado
- [ ] Pelo Tailscale, fora do Wi-Fi de casa
- [ ] Com o PC bloqueado
- [ ] «Todos os terminais»: rolagem, copiar e fechar aba no Ptyxis e no VS Code
- [ ] «Ver aqui»: teclado, acentos, copiar e colar
