# Estado do Eltob Link

Atualizado em 2026-12-13, antes de reiniciar o PC. Leia isto primeiro ao retomar; o plano por fases está em [ROADMAP.md](ROADMAP.md).

## Onde paramos

**Fase 8 (celular de verdade), em andamento.** PC e celular (SM-A366E) instalados e pareados nos dois canais. O Celular Indicator foi removido. O repositório é público: https://github.com/eltobsjr/eltob-link.

Última verificação (2026-12-13): `make check` ok, `make test` 103 testes Python ok, `make apk` ok.

## Primeiro depois de reiniciar

1. Ver o ícone novo na barra lateral, na ilha de baixo. Ele já está em `enabled-extensions`.
2. Abrir o pop-up e a janela e conferir se o celular aparece como conectado.
3. No celular, abrir o app Eltob Link e conferir o «Conectado».
4. Se não conectar, ver «Se algo não funcionar», no fim.

## Falta testar (nunca foi usado de verdade)

- [ ] Pop-up na barra da sessão real (só visto no shell isolado).
- [ ] Espelhar a tela e abrir apps do celular em janela.
- [ ] Enviar arquivo nos dois sentidos.
- [ ] Controle do PC pelo celular: o PC precisa autorizar o controle remoto (portal RemoteDesktop); sem isso o ponteiro não se mexe.
- [ ] «Tocar o PC» (no celular) e «Tocar» (no PC).
- [ ] A depuração religar sozinha ao trocar de Wi-Fi e depois de reiniciar o celular.
- [ ] Área de transferência celular → PC: o `kdeconnectd` caiu no `QtClipboard` no Wayland, pode não funcionar.
- [ ] Responder e dispensar notificação; responder SMS.
- [ ] Suspender o PC, bloquear a tela e reiniciar.

## Já confirmado no celular

- Pareamento pelo KDE Connect e Depuração por Wi-Fi por QR.
- Chegam ao PC: notificações, conversas, contatos, ligações, fotos e arquivos.
- O app do celular abre com as telas novas (Permissões, Início, Controle) e sem erro no log.

## Diferenças para o desenho e lacunas

- A tela de procurar o PC é a original do KDE, só com as cores e o nome.
- Não há a lista «Enviados hoje»: o KDE Connect não guarda histórico.
- O espelhamento não se reabre sozinho depois que o celular cai ou o PC suspende.
- A pasta das capturas (`capture_dir`) não tem campo na janela.
- «Não perturbe junto com o PC»: duas mudanças muito rápidas podem perder a segunda.
- O interruptor «Não perturbe» aparece desligado até a primeira ação.
- O pop-up mediu 334 px (e não 340) na primeira abertura, no shell isolado.
- Sem botões de ação nas notificações: o KDE Connect não os publica no D-Bus.

## Como o projeto está montado

```
ícone + popup (extension/, GJS) ─┐
                                 ├─ D-Bus io.github.eltobsjr.Link ─ service/ ─┬─ kdeconnectd ══ app (android/)
janela (app/, GTK4 + Adw) ───────┘                                            └─ adb/link-adb ─ adb, scrcpy
```

- O serviço é a única fonte de estado: propriedades em JSON, sem polling.
- `service/link_service/`: `kde.py` (D-Bus do KDE Connect), `phone.py` (SMS, contatos, arquivos, fotos, mídia), `adb.py` (pareamento, presença, diagnóstico), `desk.py` (espelhamento, ações, ajustes), `state.py`, `service.py`.
- `app/link_app/`: a janela; `model.py` é testável sem GTK.
- `adb/`: pareamento, espelhamento e ações por adb, com testes em `tests/test_adb.py`.
- `android/`: fork GPL do KDE Connect. O que é nosso está em `src/main/java/org/kde/kdeconnect/ui/eltob/`, mais tema, ícone, nome e identificador (`io.github.eltobsjr.link.phone`). Ver `android/LEIA-ME.md`.

## Comandos

| Comando | Faz |
|---|---|
| `make check` | sintaxe e contraste |
| `make test` | cerca de 70 s, D-Bus privado, KDE Connect e adb falsos |
| `make apk` | compila o app do celular (usa os certificados do sistema, o JDK do SDKMAN vem sem) |
| `./install.sh` | instala a parte do PC e copia o APK para o botão «Instalar no celular» |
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

Fora do projeto, também mudou: a `eltob-sidebar` e o `~/.config/eltob-theme/apply.py` conhecem o Eltob Link; o `kde-connect` está instalado e liberado no firewall. O repositório `eltobsjr/celular-indicator` está arquivado no GitHub. No celular, o app oficial do KDE Connect está desativado (`adb shell pm enable org.kde.kdeconnect_tp` religa).

## Se algo não funcionar

| Sintoma | O que fazer |
|---|---|
| Ícone não aparece | `gnome-extensions info link@eltobsjr.gmail.com` e `journalctl --user -b \| grep -i eltob` |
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
