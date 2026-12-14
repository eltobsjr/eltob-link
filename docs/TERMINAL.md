# Terminal no celular

Abrir os terminais do PC pelo app do Eltob Link. As sessões são do `tmux`.

## Como usar

1. **No PC:** janela → Ajustes → «Terminal pelo celular» (ou pop-up, aba Ajustes). Vem desligado e fica como você deixar.
2. **No celular:** botão «Terminal» no Início. Pede a digital ou o PIN, e de novo depois de um minuto fora do app.
3. Escolha uma sessão ou toque em «Nova sessão».

Fechar o app, perder o sinal ou desligar o ajuste não encerra nada. Só «Encerrar» (ou `exit`) mata a sessão.

- **Continuar no PC:** `tmux attach -t celular-1`.
- **Levar para o celular:** só aparece o que está no `tmux`. Comece com `tmux new -s nome`; um terminal aberto sem ele não dá para alcançar.
- **Barra:** Esc, Tab, Ctrl e Alt (valem para a próxima tecla), setas, `|` `/` `-` e Colar. Tocar no terminal abre o teclado; pinça muda o tamanho da letra; segurar seleciona e copia.
- **Rolagem:** arrastar com o dedo funciona nas sessões criadas pelo celular (`mouse on` só nelas). Nas do PC, ligue `set -g mouse on` no seu `~/.tmux.conf` se quiser.

## Como funciona

```
app (TerminalActivity) ── TLS, porta 1763 ── remote/link-terminal ── pseudoterminal ── tmux attach
                                              ▲
                                   eltob-linkd liga e desliga (propriedade D-Bus `Terminal`)
```

| Peça | Arquivo |
|---|---|
| Sessões do tmux e validação | `remote/terminal_lib.py` |
| Servidor | `remote/link-terminal` |
| Conexão e telas no app | `android/.../ui/eltob/TerminalLink.kt`, `TerminalActivity.kt` |
| Emulador de terminal | `android/src/main/java/com/termux/` (Termux v0.118.3, Apache 2.0; `TerminalSession` trocada para ler da rede) |

Mensagens no formato da Tela do PC (`[tipo][tamanho][conteúdo]`): `I` pedido em JSON (`list`, `new`, `kill`, `attach`, `resize`), `D` bytes do terminal nos dois sentidos, `C` resposta, `E` erro. Cada conexão faz um pedido; `attach` fica aberta.

O servidor do `tmux` é criado em um escopo próprio do systemd, para não morrer quando o `eltob-linkd` reinicia.

## Segurança

Quem passa daqui executa comandos como você.

- Desligado de fábrica, separado do «Acesso pelo celular»; desligado, nada escuta.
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
