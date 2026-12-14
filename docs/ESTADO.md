# Estado do Eltob Link

Atualizado em 2026-12-13. Leia isto primeiro ao retomar; o plano por fases está em [ROADMAP.md](ROADMAP.md).

## Onde paramos

Em 2026-12-14, instalado no PC e no celular, **sem commit e sem confirmação em uso**:

- **Som do PC no celular** (botão «Som» na Tela do PC) e **bitrate adaptativo** ([TELA-DO-PC.md](TELA-DO-PC.md)). Ideias tiradas do [TailRemote](https://github.com/LewisOrton/tailremote); HEVC e ponteiro local ficaram de fora (sem codificador e sem a posição do ponteiro).
- **Espelhar aqui** na aba Tela ([INTERFACE.md](INTERFACE.md)). Só aparece depois de sair e entrar na sessão. Testado só no rig, com uma janela de mentira no lugar do `scrcpy`.

Feito depois do que está abaixo, com commit no ramo `terminal-e-janela-nova` (sem push), instalado no PC e no celular e sem confirmação em uso:

- **Terminal no celular** ([TERMINAL.md](TERMINAL.md)): sessões do `tmux`, digital ou PIN, funciona com o PC bloqueado. Desligado de fábrica.
- **Nome:** textos do PC falam «Eltob Link»; os atalhos do KDE Connect somem do menu (o `install.sh` cria cópias em `~/.local/share/applications`, o `make uninstall` apaga).
- **Janela nova** ([INTERFACE.md](INTERFACE.md)): celular na lateral, Conversas, Arquivos e fotos, Celular e Este PC. Desenho: https://claude.ai/artifact/EiLA8WVx9TpX4wMm2APxv8. Feche a janela antiga antes de abrir.
- **App do celular:** Início separado por assunto, tela de procurar o PC redesenhada e botões que não quebram mais em duas linhas.
- **Tailscale:** IP do PC adicionado no app; falta testar fora do Wi-Fi de casa.

Três coisas novas, todas com commit e instaladas no PC e no celular (SM-A366E), **ainda sem confirmação em uso**:

- **Tela do PC no celular** ([TELA-DO-PC.md](TELA-DO-PC.md)), com o acesso ligado. Três modos (Toque, Trackpad, Mouse) e escolha de tela ou todas.
- **Pop-up com as nove abas** ([INTERFACE.md](INTERFACE.md)). Só aparece na sessão real depois de sair e entrar.
- **Janela mais cheia.** Feche a que estiver aberta antes de reabrir.

O restante (fase 8) foi testado em uso real e está ok, numa confirmação geral, sem conferência item por item. O Celular Indicator foi removido. O repositório é público: https://github.com/eltobsjr/eltob-link.

Última verificação (2026-12-13): `make check` ok, `make test` 118 testes Python e 9 de Node ok, `make apk` ok, capturas do rig sem erro.

## Preparação para divulgar (2026-12-14)

Feito: `ruff` + `.editorconfig`, `make lint`, CI em `.github/workflows/ci.yml` (roda num Fedora 44; conferido no podman, ainda não no GitHub), `CONTRIBUTING.md`, `SECURITY.md`, `android/README.md` próprio.

Falta decidir: apagar `android/fastlane`, `android/.gitlab*` (são do KDE); dividir `adb/link-adb` (1200 linhas); interface só em português; ligar o aviso privado de falhas no GitHub.

## Próximos passos

1. Depois de reiniciar o PC: **ligar «Terminal pelo celular»** (janela → Este PC). Ainda está desligado: o serviço que rodava antes era anterior à instalação. Depois, a lista «A confirmar» de [TERMINAL.md](TERMINAL.md).
2. Usar cada aba do pop-up e a janela nova com o celular.
3. No celular, abrir «Tela do PC» e percorrer a lista «Testes» de [TELA-DO-PC.md](TELA-DO-PC.md).
4. Opcional: `sudo dnf install gstreamer1-plugins-bad-freeworld` e ver se a NVIDIA entra (60 fps).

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
- `adb/`: pareamento, espelhamento e ações por adb, com testes em `tests/test_adb.py`.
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
