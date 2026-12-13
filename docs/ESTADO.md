# Estado do Eltob Link

Atualizado em 2026-12-13. Leia isto primeiro ao retomar; o plano por fases está em [ROADMAP.md](ROADMAP.md).

## Onde paramos

Fases 0 a 7 construídas. **Fase 8 começou** (2026-12-13): instalado na sessão real com `./install.sh`, extensão incluída em `enabled-extensions` (vale no próximo login), celular pareado pelo KDE Connect. O serviço leu conexão e bateria; avisos, conversas e contatos vieram vazios (conferir permissões no app do celular). Falta parear a Depuração por Wi-Fi. Depois de instalar, foi preciso `ReloadConfig` no D-Bus da sessão para o serviço ser ativável.

Publicado em https://github.com/eltobsjr/eltob-link (público) em 2026-12-13.

Última verificação (2026-12-13): `make check` ok, `make test` 103 testes Python e 7 Node, `tests/rig/rig.sh` 18 capturas sem erro.

## Fase 8: resultado no celular (2026-12-13, SM-A366E)

- Depuração por Wi-Fi pareada por QR. Chegaram: conversas, ligações, contatos (43), fotos, montagem de arquivos e notificação de teste.
- Arquivos: a primeira montagem falhou («dispositivo não responde») com a permissão já concedida; funcionou na tentativa seguinte.
- Notificações só apareceram depois de desligar e religar o acesso: `adb shell cmd notification disallow_listener/allow_listener`.
- Contatos ficaram em 0 logo após o pareamento; vieram ao recarregar depois.
- Em estudo: app próprio no celular (fork do KDE Connect Android). Telas para o dono aprovar: https://claude.ai/artifact/XUatepJY595Ldm17usd34j

- O Celular Indicator foi removido deste PC em 2026-12-13, a pedido do dono.
- App do celular aprovado: em construção em `~/dev/linux/eltob-link-android` (fork do KDE Connect, ramo `eltob`). Compilar com `JAVA_TOOL_OPTIONS=-Djavax.net.ssl.trustStore=/etc/pki/java/cacerts` (o JDK do SDKMAN está sem certificados).

## App do celular (2026-12-13)

- Instalado no SM-A366E como `io.github.eltobsjr.link.phone`; pareado pelo KDE Connect. Código em `android/` deste repositório (monorepo); cópia do ajudante antigo e do histórico do KDE em `~/.local/share/eltob-link-dev/`.
- Compilar: `make apk`, depois `./install.sh` para a janela do PC ter o APK novo. Chave em `~/.local/share/eltob-link-dev/` (`app.keystore`, `app.pass`): sem ela não se atualiza o app por cima.
- App oficial desativado, não desinstalado: `adb shell pm enable org.kde.kdeconnect_tp` religa. O pareamento antigo foi removido do PC.
- Por fazer: tela de busca de PCs ainda é a original com as cores novas; lista «Enviados hoje» do desenho não existe (o KDE não guarda histórico); controle do mouse pede autorização no PC (portal RemoteDesktop); testar religar depuração ao trocar de rede.

## Próximo passo: fase 8, na ordem

1. Instalar o app **KDE Connect** no celular.
2. Conferir que o celular e o PC estão na mesma rede.
3. `cd ~/dev/linux/eltob-link && ./install.sh`, sair e entrar na sessão, `gnome-extensions enable link@eltobsjr.gmail.com`.
4. Na janela, Ajustes → Parear: KDE Connect primeiro, depois a Depuração por Wi-Fi (QR ou código).
5. Ajustes → «Instalar no celular» (app que religa a depuração).
6. Percorrer a lista «A confirmar» abaixo e a paridade do ROADMAP.
7. Só com tudo certo: desinstalar o Celular Indicator e limpar as referências (ver «Fora deste repositório»).

## A confirmar no celular

| O quê | Por que há dúvida |
|---|---|
| O app do celular ganha `WRITE_SECURE_SETTINGS` e religa a depuração | O APK compila e assina, mas nunca rodou (não há imagem de emulador nesta máquina) |
| O aviso de Wi-Fi novo dispara com o app fechado | A Samsung restringe apps em segundo plano |
| Quantas vezes o Android pede «confiar nesta rede» | Comportamento do sistema por rede nova |
| Área de transferência celular → PC | O `kdeconnectd` pode não conseguir escrever no GNOME Wayland |
| SMS, anexos, contatos, fotos e SFTP | Assinaturas D-Bus lidas do código do KDE Connect, nunca exercitadas de verdade. SMS, contatos e arquivos pedem permissão no app |
| Resposta e dispensa de notificação | Idem |
| Pareamento por QR | O diagnóstico avisou que o firewall não libera mDNS na zona padrão. Se atrapalhar: `sudo firewall-cmd --add-service=mdns --permanent && sudo firewall-cmd --reload` |

## Lacunas conhecidas (o Celular Indicator faz, o Eltob Link não)

Resolver antes de desinstalar o antigo, ou decidir que não precisa.

- **Reabrir o espelhamento sozinho** depois que o celular cai ou o PC suspende. O antigo tem a opção «Reconectar quando o celular voltar»; o novo só reconecta a presença.
- **Comando de terminal `celular`** (`~/.local/bin/celular`): não foi portado.
- **Pasta das capturas:** o ajuste `capture_dir` existe no serviço, sem campo na janela.

## Defeitos pequenos anotados, sem correção

- «Não perturbe junto com o PC»: duas mudanças muito rápidas no GNOME podem perder a segunda (a ação anterior ainda está rodando).
- O interruptor «Não perturbe» da página Tela aparece desligado até a primeira ação, porque o estado do celular ainda não é lido.
- O popup mediu 334 px (e não 340) na primeira abertura, no shell isolado. Causa não investigada.
- Os botões de ação das notificações não existem: o KDE Connect não os publica no D-Bus.

## Como o projeto está montado

```
ícone + popup (extension/, GJS) ─┐
                                 ├─ D-Bus io.github.eltobsjr.Link ─ service/ ─┬─ kdeconnectd ─ celular
janela (app/, GTK4 + Adw) ───────┘                                            └─ adb/link-adb ─ adb, scrcpy
android/  → app do celular (fork do KDE Connect; religa a Depuração por Wi-Fi). Ver android/LEIA-ME.md
```

- O serviço é a única fonte de estado: propriedades em JSON (`State`, `Notifications`, `Conversations`, `Messages`, `Contacts`, `Files`, `Media`, `Mirror`, `Desk`, `Settings`, `Pairing`, `Diagnosis`). Sem polling.
- `service/link_service/`: `kde.py` (D-Bus do KDE Connect), `phone.py` (SMS, contatos, arquivos, fotos, mídia), `adb.py` (pareamento, presença, diagnóstico), `desk.py` (espelhamento, ações, ajustes), `state.py`, `service.py`.
- `app/link_app/`: `main.py`, `pages.py` (Início, Ajustes, Pareamento), `pages_phone.py` (Avisos, Mensagens, Ligar), `pages_media.py` (Fotos, Arquivos), `pages_desk.py` (Apps, Tela), `widgets.py`, `model.py` (testável sem GTK), `client.py`.
- `adb/`: o backend do Celular Indicator portado, com os testes em `tests/test_adb.py`.

Instalado em `~/.local/share/eltob-link/` (serviço, adb, janela, `venv` com `segno`, cópia do `scrcpy`, `helper.apk`), ajustes em `~/.config/eltob-link/`, estado e logs em `~/.local/state/eltob-link/`.

## Decisões e porquês

- **Sem fork do KDE Connect:** o `kdeconnectd` do Fedora é o motor e o app oficial fica no celular.
- **Dois canais separados na interface:** KDE Connect (qualquer rede) e adb (precisa da Depuração por Wi-Fi).
- **Visual:** Padrão Eltob da barra lateral (https://claude.ai/artifact/3QPiUuNambc9gZeEZUNvFR). Telas aprovadas em 2026-12-13. Os templates usam o azul da paleta, não o destaque do sistema.
- **Desvios do desenho:** o sinal é o da operadora (o KDE Connect não informa o Wi-Fi); a hora da notificação é a de chegada no PC.
- **Proteções do espelhamento:** GPU integrada, escopo do systemd (memória, CPU, processos), watchdog. Não remover: existem por causa de travamentos.

## Fora deste repositório (mudado em 2026-12-13)

- `~/tools/sistema/barra-lateral/eltob-sidebar@eltobsjr.gmail.com/extension.js`: `HANDLE_GROUP` inclui `link@eltobsjr.gmail.com`. Backup em `barra-lateral/backup-sidebar-20261213-antes-link/`; anotado no README de lá.
- `~/.config/eltob-theme/apply.py`: gera também o CSS do Eltob Link. Cópia anterior em `apply.py.antes-link`.
- Artefato «Padrão Eltob»: ganhou os componentes `Link*` e o ícone no preview da barra.
- Sistema: `kde-connect` instalado e serviço liberado no firewall (feito pelo dono). GSConnect não está ativo.
- `~/dev/linux/celular-indicator`: tem alterações não commitadas anteriores a este projeto (`extension/extension.js`, `extension/stylesheet.tpl.css`, `.codex/`), que não foram tocadas.

## Testes

- `make check`: sintaxe e contraste.
- `make test`: cerca de 70 s, barramento privado, `tests/fakes/adb` e `tests/fake_kdeconnectd.py`.
- `tests/rig/rig.sh <pasta>`: cerca de 1,5 min, um por vez (usa um socket Wayland de nome fixo). Precisa das extensões da barra instaladas. As capturas do diagnóstico mostram o nome do Wi-Fi real: não publicar.
- `make apk` compila o app do celular (Gradle).
