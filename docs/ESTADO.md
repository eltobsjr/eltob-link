# Estado do Eltob Link

Atualizado em 2026-12-28. Leia isto primeiro ao retomar; o plano por fases está em [ROADMAP.md](ROADMAP.md).

## Onde paramos

**Novo (2026-12-25): Caixa de som** ([CAIXA-DE-SOM.md](CAIXA-DE-SOM.md)), o som do PC no celular e o contrário, por USB, Wi-Fi ou Bluetooth. Instalada no PC e no celular; o som do PC no celular por Wi-Fi funcionou em uso. O atraso por Wi-Fi foi baixado em 2026-12-26 (ver «Próximos passos»). O que segue é o estado de antes dela.

Tudo está na `main` (desde 2026-12-14, sem PR). O CI ficou vermelho de 2026-12-25 a 2026-12-28 por avisos do `ruff`, já corrigidos; rode `make lint` antes de enviar. Instalado no PC e no celular, com o `eltob-linkd` reiniciado.

O que entrou no dia 14:

- **Janela com uma página por função:** menu em «Celular no PC» e «PC no celular», Ajustes em quatro abas ([INTERFACE.md](INTERFACE.md)). Desenho: https://claude.ai/artifact/KCDWjBD2AVGm8LEzT6Ucsj.
- **Controle de jogo** (com teste dos botões na janela) e **segunda tela** ([CONTROLE-E-SEGUNDA-TELA.md](CONTROLE-E-SEGUNDA-TELA.md)).
- **«Todos os terminais»** (cada terminal novo abre no `tmux`) e **terminal dentro da janela** ([TERMINAL.md](TERMINAL.md)).
- **App do celular:** Início por assunto (Telas, Controlar o PC, Mais).
- README com todas as funções e capturas novas.

Antes disso (PRs [#1](https://github.com/eltobsjr/eltob-link/pull/1) e [#2](https://github.com/eltobsjr/eltob-link/pull/2)): Tela do PC no celular com som, Terminal, Espelhar aqui, pop-up com nove abas, extensão renomeada para `link@eltobsjr.github.io`, CI, `CONTRIBUTING.md`, `SECURITY.md`.

**Ligado neste PC:** Tela e 2ª tela, controle de jogo, terminal, «Todos os terminais», envio automático do que se copia e Não perturbe junto.

## A confirmar em uso

- Caixa de som: som do celular no PC, USB, Bluetooth e uso longo com a tela apagada (lista em [CAIXA-DE-SOM.md](CAIXA-DE-SOM.md)).
- Controle de jogo: analógicos, botões juntos, Steam, atraso, e o teste dos botões acendendo.
- Segunda tela: nitidez, toque no lugar certo, girar, sair e voltar.
- Janela: salvar e copiar foto, notificações «Por app», «Atender»/«Desligar».
- Som na Tela do PC, Espelhar aqui e o Terminal (lista «A confirmar» de [TERMINAL.md](TERMINAL.md)).
- Tailscale fora do Wi-Fi de casa.

O restante (fase 8) foi testado em uso real e está ok, numa confirmação geral. O repositório é público: https://github.com/eltobsjr/eltob-link.

Última verificação (2026-12-26): `make check`, `make test` (137 testes Python e 9 de Node), os 6 do `DriftTest` e `make apk` sem erro; o APK está instalado no celular. Em 2026-12-28, `make check`, `make lint` e `make test` sem erro no PC.

## Próximos passos

**Atraso da caixa de som: feito em 2026-12-26, por Wi-Fi.** A fila no celular caiu de cerca de 100 para 13 a 43 ms. As causas eram o celular em 2,4 GHz, a busca de redes do PC a cada 70 s e a folga (`Drift`), que levava uns 24 minutos para baixar; o caminho rápido do Android já funcionava. Medidas e como diagnosticar em [CAIXA-DE-SOM.md](CAIXA-DE-SOM.md). O ajuste do Wi-Fi é da máquina, não do repositório.

**Segunda rodada, em 2026-12-28 (falta ouvir):** pico único da rede não segura mais o atraso por 30 s, pacote perdido é reenviado em 40 ms em vez de 200, e as emendas do som são suavizadas (nada disso foi ouvido ainda). Só testado em laboratório (números em [CAIXA-DE-SOM.md](CAIXA-DE-SOM.md)); a parte do PC e o APK não foram instalados, e o commit não foi enviado ao GitHub até o dono aprovar de ouvido. O UDP cifrado ficou como proposta no mesmo arquivo.

Ao apagar a tela ainda há uma falha curta, da busca de redes do Android. Falta: uso longo com a tela apagada e comparar com o cabo USB.

Depois:

1. **Sair da sessão e entrar de novo**, para o pop-up carregar a versão nova.
2. Passar pela lista «A confirmar em uso».
3. Só então divulgar. Faltam capturas do Espelhar aqui no README, e uma primeira versão marcada (tag e release) ajudaria quem chega.
4. Opcional: `sudo dnf install gstreamer1-plugins-bad-freeworld` e ver se a NVIDIA entra (60 fps).

## Armadilhas já conhecidas

- Saída de som criada pelo `pw-record` anda no relógio do alto-falante do PC e perde ~20 ms a cada engasgo dele: use `module-null-sink`.
- O TCP do Linux espera 200 ms para reenviar um pacote perdido sem aviso: em som, use `TCP_RTO_MIN_US`.
- O `pw-record` junta 21 ms antes de escrever num pipe: `stdbuf -o0`.
- `PR_SET_PDEATHSIG` vale para a thread que criou o filho, não para o processo.
- O `test_css` confere a escala de letra e de cantos só do que é nosso; o bloco `@pecas` do pop-up é gerado no Eltob UI.
- Pico de atraso no Wi-Fi pode ser busca de redes, no PC ou no celular: compare com `iw event -t` antes de culpar a rede ou a economia de energia.
- O `openh264enc` só respeita o bitrate com `enable-frame-skip=true`.
- O pop-up do Shell fica acima de qualquer janela: não dá para pôr uma janela dentro dele (por isso o `dock.js` desenha em volta).
- No GNOME 50, `addChrome` não aceita `affectsInputRegion`.
- `ruff`: script sem extensão só é conferido se `extend-include` tiver o caminho (`adb/link-adb`), não o nome solto.
- O CI roda num Fedora sem rede local: os testes de espelhamento por adb são pulados lá; rode `make test` aqui.

## Diferenças para o desenho e lacunas

- Na janela, «Ponto de acesso» só abre a tela dele no celular (sem interruptor), e a tela do celular não tem prévia ao vivo.
- Não há a lista «Enviados hoje»: o KDE Connect não guarda histórico.
- O espelhamento não se reabre sozinho depois que o celular cai ou o PC suspende.
- A pasta das capturas (`capture_dir`) não tem campo na janela.
- «Não perturbe junto com o PC»: duas mudanças muito rápidas podem perder a segunda.
- O interruptor «Não perturbe» aparece desligado até a primeira ação.
- No pop-up, o anexo de mensagem aparece como botão, sem miniatura; Ajustes traz só o principal.
- LT e RT do controle são tudo ou nada; o jogo não faz o celular vibrar.
- A janela marca com «1» a página do «PC no celular» em uso, o que o desenho não tinha.
- Sem botões de ação nas notificações: o KDE Connect não os publica no D-Bus.

## Como o projeto está montado

```
ícone + popup (extension/, GJS) ─┐
                                 ├─ D-Bus io.github.eltobsjr.Link ─ service/ ─┬─ kdeconnectd ══ app (android/)
janela (app/, GTK4 + Adw) ───────┘                                            ├─ adb/link-adb ─ adb, scrcpy
                                                                              └─ remote/link-{remote,terminal,gamepad,speaker} ═ app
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
| `python3 tests/lab/som.py <pasta>` | mede o atraso da caixa de som numa rede simulada, 1 min, sem sudo |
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
