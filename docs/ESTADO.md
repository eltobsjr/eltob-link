# Estado do Eltob Link

Atualizado em 2026-12-14. Leia isto primeiro ao retomar; o plano por fases está em [ROADMAP.md](ROADMAP.md).

## Onde paramos

Em 2026-12-14 tudo abaixo entrou na `main` (PRs [#1](https://github.com/eltobsjr/eltob-link/pull/1) e [#2](https://github.com/eltobsjr/eltob-link/pull/2)), com o CI passando. Está instalado no PC e no celular, **sem confirmação em uso**:

- **Som do PC no celular** (botão «Som» na Tela do PC) e **bitrate adaptativo** ([TELA-DO-PC.md](TELA-DO-PC.md)). Ideias tiradas do [TailRemote](https://github.com/LewisOrton/tailremote); HEVC e ponteiro local ficaram de fora (sem codificador e sem a posição do ponteiro).
- **Espelhar aqui** na aba Tela ([INTERFACE.md](INTERFACE.md)). Testado só no rig, com uma janela de mentira no lugar do `scrcpy`.
- **Terminal no celular** ([TERMINAL.md](TERMINAL.md)): sessões do `tmux`, digital ou PIN, funciona com o PC bloqueado. Desligado de fábrica.
- **Tela do PC no celular** ([TELA-DO-PC.md](TELA-DO-PC.md)): três modos e escolha de tela.
- **Janela nova e pop-up com nove abas** ([INTERFACE.md](INTERFACE.md)). Desenho: https://claude.ai/artifact/EiLA8WVx9TpX4wMm2APxv8.
- **App do celular:** Início separado por assunto e tela de procurar o PC redesenhada.
- **Nome:** textos do PC falam «Eltob Link»; os atalhos do KDE Connect somem do menu.
- **Tailscale:** IP do PC adicionado no app; falta testar fora do Wi-Fi de casa.

**Preparação para divulgar:** `ruff` + `.editorconfig`, `make lint`, CI, `CONTRIBUTING.md`, `SECURITY.md`, resumo em inglês, restos do KDE removidos, `adb/link-adb` dividido em `adb/link_adb/`. A extensão agora é `link@eltobsjr.github.io` (a `eltob-sidebar` e o `~/.config/eltob-theme/apply.py` acompanharam).

O restante (fase 8) foi testado em uso real e está ok, numa confirmação geral. O repositório é público: https://github.com/eltobsjr/eltob-link.

Última verificação (2026-12-14): `make check`, `make lint`, `make test` (119 testes Python e 9 de Node), `make apk` e o rig sem erro.

## Janela com uma página por função (2026-12-14)

Menu em «Celular no PC» e «PC no celular», Ajustes em quatro abas ([INTERFACE.md](INTERFACE.md)). Conferida no rig; teste dos botões e terminal embutido conferidos num compositor isolado. Falta ver em uso: salvar e copiar foto, «Por app» e o teste dos botões com o celular de verdade (precisa do `eltob-linkd` reiniciado).

## Ligado neste PC (2026-12-14)

Acesso pelo celular, Terminal pelo celular e envio automático do que se copia; extensão `link@eltobsjr.github.io` habilitada; aviso privado de falhas ligado no GitHub. No app, o «Som» da Tela do PC vem desligado: tocar uma vez, ele lembra.

Depois disso, direto na `main`: **«Todos os terminais»** (cada terminal novo abre no `tmux`) e **«Ver aqui»** (terminal dentro da janela), em [TERMINAL.md](TERMINAL.md). A lateral da janela voltou aos 232 px do desenho.

Também na `main`: **controle de jogo** e **segunda tela** ([CONTROLE-E-SEGUNDA-TELA.md](CONTROLE-E-SEGUNDA-TELA.md)), testados só no PC. Pop-up, janela e app reorganizados em torno deles (cartão «O celular neste PC»; Início do app por assunto).

## Próximos passos

1. **Sair da sessão e entrar de novo** (identificador novo da extensão; o serviço também passa a rodar o código novo).
2. Testar **Espelhar aqui**, o **som** e a **Tela do PC** (lista em [TELA-DO-PC.md](TELA-DO-PC.md)) e o Terminal (lista «A confirmar» de [TERMINAL.md](TERMINAL.md)).
3. Só então divulgar. Faltam capturas do Espelhar aqui no README, e uma primeira versão marcada (tag e release) ajudaria quem chega.
4. Opcional: `sudo dnf install gstreamer1-plugins-bad-freeworld` e ver se a NVIDIA entra (60 fps).

## Armadilhas já conhecidas

- O `openh264enc` só respeita o bitrate com `enable-frame-skip=true`.
- O pop-up do Shell fica acima de qualquer janela: não dá para pôr uma janela dentro dele (por isso o `dock.js` desenha em volta).
- No GNOME 50, `addChrome` não aceita `affectsInputRegion`.
- `ruff`: script sem extensão só é conferido se `extend-include` tiver o caminho (`adb/link-adb`), não o nome solto.
- O CI roda num Fedora sem rede local: os testes de espelhamento por adb são pulados lá; rode `make test` aqui.

## Diferenças para o desenho e lacunas

- No pop-up, a barra de rolagem passa por cima da borda dos cartões (visto nas capturas).
- Na janela, «Ponto de acesso» só abre a tela dele no celular (sem interruptor), e a tela do celular não tem prévia ao vivo.
- Não há a lista «Enviados hoje»: o KDE Connect não guarda histórico.
- O espelhamento não se reabre sozinho depois que o celular cai ou o PC suspende.
- A pasta das capturas (`capture_dir`) não tem campo na janela.
- «Não perturbe junto com o PC»: duas mudanças muito rápidas podem perder a segunda.
- O interruptor «Não perturbe» aparece desligado até a primeira ação.
- O pop-up mediu 334 px (e não 340) na primeira abertura, no shell isolado.
- No pop-up, o anexo de mensagem aparece como botão, sem miniatura; Ajustes traz só o principal.
- Sem botões de ação nas notificações: o KDE Connect não os publica no D-Bus.

## Como o projeto está montado

```
ícone + popup (extension/, GJS) ─┐
                                 ├─ D-Bus io.github.eltobsjr.Link ─ service/ ─┬─ kdeconnectd ══ app (android/)
janela (app/, GTK4 + Adw) ───────┘                                            ├─ adb/link-adb ─ adb, scrcpy
                                                                              └─ remote/link-remote ═ app (tela do PC)
```

- O serviço é a única fonte de estado: propriedades em JSON, sem polling.
- `service/link_service/`: `kde.py` (D-Bus do KDE Connect), `phone.py` (SMS, contatos, arquivos, fotos, mídia), `adb.py` (pareamento, presença, diagnóstico), `desk.py` (espelhamento, ações, ajustes), `state.py`, `service.py`.
- `extension/`: `extension.js` (indicador, abas, rascunhos), `tabs.js` (conteúdo de cada aba), `widgets.js` e `model.js` (testável sem GNOME).
- `app/link_app/`: a janela; `model.py` é testável sem GTK.
- `adb/`: pareamento, espelhamento e ações por adb (entrada `link-adb`, código em `link_adb/`), com testes em `tests/test_adb.py`.
- `android/`: fork GPL do KDE Connect. O que é nosso está em `src/main/java/org/kde/kdeconnect/ui/eltob/`, mais tema, ícone, nome e identificador (`io.github.eltobsjr.link.phone`). Ver `android/README.md`.

## Comandos

| Comando | Faz |
|---|---|
| `make check` | sintaxe e contraste |
| `make test` | cerca de 70 s, D-Bus privado, KDE Connect e adb falsos; inclui a tela do PC |
| `make apk` | compila o app do celular (usa os certificados do sistema, o JDK do SDKMAN vem sem) |
| `./install.sh` (depois, reiniciar o `eltob-linkd` ou a sessão) | instala a parte do PC e copia o APK para o botão «Instalar no celular» |
| `tests/rig/rig.sh <pasta>` | capturas num GNOME Shell isolado; as do diagnóstico mostram o nome do Wi-Fi real, não publicar |

Atualizar o app no celular: `make apk` e `adb install -r android/build/outputs/apk/release/*.apk`.

## Onde fica cada coisa fora do repositório

| Caminho | O que é |
|---|---|
| `~/.local/share/eltob-link/` | programa instalado (o instalador recria) |
| `~/.local/share/eltob-link-dev/app.keystore` e `app.pass` | **chave de assinatura: fazer backup.** Sem ela não se atualiza o app por cima |
| `~/.local/share/eltob-link-dev/kdeconnect-upstream.git` | histórico do KDE, para trazer atualizações |
| `~/.local/share/eltob-link-dev/backup/` | cópia do Celular Indicator, com um commit e mudanças que não foram ao GitHub |
| `~/.local/share/eltob-link-dev/antigo-ajudante/` | o app auxiliar que o app novo substituiu |
| `~/.config/eltob-link/`, `~/.local/state/eltob-link/` | ajustes, estado e logs |

Fora do projeto, também mudou: a `eltob-sidebar` e o `~/.config/eltob-theme/apply.py` conhecem o Eltob Link; o `kde-connect` está instalado e liberado no firewall. O repositório `eltobsjr/celular-indicator` foi apagado do GitHub em 2026-12-13; o histórico está na cópia em `backup/`. No celular, o app oficial do KDE Connect está desativado (`adb shell pm enable org.kde.kdeconnect_tp` religa).

## Se algo não funcionar

| Sintoma | O que fazer |
|---|---|
| Ícone não aparece | `gnome-extensions info link@eltobsjr.github.io` e `journalctl --user -b \| grep -i eltob` |
| Serviço «not activatable» | `busctl --user call org.freedesktop.DBus /org/freedesktop/DBus org.freedesktop.DBus ReloadConfig` |
| Celular não aparece | mesmo Wi-Fi; abrir o app no celular; `kdeconnect-cli -l` |
| Tela não espelha | ligar a Depuração por Wi-Fi no celular; a janela tem diagnóstico |
| Pareamento por QR falha | `sudo firewall-cmd --add-service=mdns --permanent && sudo firewall-cmd --reload` |
| Arquivos ou fotos não carregam | tentar de novo: a primeira montagem já falhou uma vez («dispositivo não responde») |
| Notificações não chegam | no celular, desligar e religar o acesso a notificações do app |

## Decisões e porquês

- **O `kdeconnectd` do Fedora é o motor no PC, sem fork.** No celular há fork (decidido em 2026-12-13): só visual, nome e religar a depuração.
- **Monorepo público** (pedido do dono): nada de dado pessoal no repositório. `android/` é GPL; o resto é MIT.
- **Dois canais separados na interface:** KDE Connect (obrigatório) e adb (precisa da Depuração por Wi-Fi). O KDE Connect não espelha a tela.
- **Visual:** Padrão Eltob da barra lateral (https://claude.ai/artifact/3QPiUuNambc9gZeEZUNvFR). Telas do celular aprovadas em https://claude.ai/artifact/XUatepJY595Ldm17usd34j. Azul da paleta, não o destaque do sistema.
- **Desvios do desenho no PC:** o sinal é o da operadora; a hora da notificação é a de chegada no PC.
- **Proteções do espelhamento:** GPU integrada, escopo do systemd, watchdog. Não remover: existem por causa de travamentos.
