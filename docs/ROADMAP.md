# Roadmap: o substituto do Celular Indicator

Nome provisório: **Eltob Link** (`link@eltobsjr.github.io`, repositório `~/dev/linux/eltob-link`).
**Registro histórico:** plano inicial, não acompanha o que o projeto é hoje (há um app próprio no celular, por exemplo).

Escrito em 2026-12-13. Substitui o redesign "estilo Phone Link" anotado no `CLAUDE.md`.

## Decisões

- App próprio, **sem fork**: o `kdeconnectd` do Fedora é o motor, falado por D-Bus, e o app KDE Connect oficial fica no celular sem modificação.
- O Celular Indicator é **substituído por inteiro**. Ele só sai quando o novo cobrir tudo que ele faz (lista de paridade abaixo).
- Visual construído sobre o **Padrão Eltob da barra lateral** (https://claude.ai/artifact/3QPiUuNambc9gZeEZUNvFR).
- **Construir primeiro, testar no celular depois.** Até lá, os testes usam um KDE Connect falso no D-Bus, escrito a partir do código-fonte dele.

## Arquitetura

```
ícone na barra + popup 340 px (GJS) ─┐
                                     ├─ D-Bus ─ serviço (Python) ─┬─ kdeconnectd ─ app KDE Connect
janela (GTK4 + libadwaita, Python) ──┘                            └─ adb / scrcpy (backend atual)
```

O serviço é a única fonte de estado. A extensão e a janela só desenham e pedem ações.

Há **dois canais** com o celular, e a interface precisa mostrar cada um separado:

| Canal KDE Connect (funciona em qualquer rede) | Canal adb (precisa da Depuração por Wi-Fi) |
|---|---|
| notificações, SMS, contatos, arquivos, fotos, área de transferência, mídia, bateria, sinal, encontrar celular, aviso de chamada | espelhamento, apps em janela, ligar/atender/desligar, histórico, controles, captura, câmera, Não perturbe, ponto de acesso |

Sem o adb, os botões dele aparecem desligados com o motivo, e o resto continua funcionando.

## Design

Fonte: temas e modelos de `~/dev/linux/eltob-ui` (antes, `tokens.json` e `~/.config/eltob-theme/apply.py`). Nenhum hex no código.

**Barra.** Na ilha de baixo, logo abaixo do WhatsApp e acima do ⋯ (`HANDLE_GROUP` da `eltob-sidebar`): ícone 18 e, embaixo, a bateria em `bar-value`. Cor só para estado.

**Pop-up (340 px).** Cabeçalho, abas com as seções da janela e «Abrir janela». Como ficou em [INTERFACE.md](INTERFACE.md).

**Janela.** O padrão atual só cobre barra e popups. Ela usa os mesmos tokens e ganha uma seção nova no design system:

| Peça nova | Base nos tokens |
|---|---|
| Barra lateral (76 px, ícone 18) | `island-bg`, `hairline`, `radius-xl`, item aberto `pressed` + `accent`, como a barra do sistema |
| Fundo da janela | `base` |
| Cartões e linhas | `card-bg`, `radius-lg`, linha de 40 px |
| Balão de conversa | recebido `surface0`, enviado `accent` com texto `crust`, `radius-lg` |
| Miniatura de foto | grade de 4 px, `radius-md` |
| Teclado de discagem | botão secundário, número em `pop-figure` |

Seções: Início, Notificações, Mensagens, Chamadas, Fotos, Arquivos, Apps, Tela, Ajustes.

## Fases

Cada fase termina com `make check` e `make test` passando.

### 0. Desenho (aprovação antes de programar)
- [x] Prévias da barra, do popup e de cada seção da janela, como componentes do design system.
- [x] Estados: sem celular, só KDE Connect, completo, offline, erro.
- **Pronto quando:** as telas estiverem aprovadas. *Aprovadas em 2026-12-13.*

### 1. Fundação
- [x] Repositório com a estrutura da família (`extension/`, `app/`, `service/`, `scripts/`, `tests/`, `Makefile`, `install.sh`).
- [x] Gerador de CSS a partir dos tokens, para St e para GTK.
- [x] Instalar `kde-connect` e liberar o serviço no firewall (pede `sudo`).
- [x] Serviço D-Bus e `kdeconnectd` falso para os testes.
- [x] Garantir que o GSConnect não está ativo junto (disputam a mesma porta).
- **Pronto quando:** o serviço publica o estado do celular falso.

### 2. Barra e popup
- [x] Indicador, popup e inclusão na `eltob-sidebar`.
- [x] Sem polling e sem trabalho pesado no `gnome-shell`.
- **Pronto quando:** o teste isolado (`rig-popups.sh`) gerar as capturas iguais ao desenho. *Feito em 2026-12-13 com `tests/rig/rig.sh`.*

### 3. Janela e pareamento
- [x] Janela com barra lateral e cabeçalho de status, e ligar os botões «Abrir janela» e ajustes do popup.
- [x] Assistente de pareamento: primeiro KDE Connect, depois adb (QR ou código), este opcional.
- [x] Diagnóstico com os erros em português do backend atual.
- **Pronto quando:** der para parear os dois canais só pela janela. *Feito em 2026-12-13, falta testar com o celular (fase 8).*

### 4. Notificações e mensagens
- [x] Notificações: responder e dispensar.
- [ ] Botões de ação das notificações: **o KDE Connect não os publica no D-Bus** (só mostra na notificação do próprio sistema). Fora, salvo mudança lá.
- [x] SMS: conversas por contato, balões, anexos, enviar.
- [x] Contatos com foto.
- *Feito em 2026-12-13 contra o KDE Connect falso.*

### 5. Arquivos, fotos e área de transferência
- [x] Enviar por botão e arrastar-e-soltar; lista dos arquivos e links recebidos.
- [x] Galeria das fotos recentes; os arquivos do celular (SFTP) abrem no gerenciador de arquivos.
- [x] Área de transferência PC → celular pela extensão (opcional, desligada de fábrica; senhas marcadas não saem).
- [ ] Celular → PC: depende de o `kdeconnectd` conseguir escrever na área de transferência no GNOME Wayland. **A confirmar na fase 8.** Se escrever, o `winv-clipboard` já guarda sozinho.

### 6. Tela, apps, chamadas e controles
- [x] Trazer `celular-backend` e `celular_lib.py` (agora `adb/link-adb` e `adb/adb_lib.py`), com os testes.
- [x] Proteções contra travamento: scrcpy só na GPU integrada, escopo do systemd com teto de memória e CPU, watchdog.
- [x] Espelhamento, apps em janela, discagem, histórico, controles e opções.
- [x] Controle de mídia e encontrar o celular.

### 7. Reconexão sem intervenção
- [x] App do celular (`android/`, pacote `io.github.eltobsjr.linkhelper`) que religa a Depuração por Wi-Fi quando um Wi-Fi aparece e depois de reiniciar. A porta nova não precisa ser informada: o PC a descobre pelo mDNS.
- [x] Instalação pela janela (Ajustes → «Instalar no celular»), que concede `WRITE_SECURE_SETTINGS`.
- [x] No PC: ao trocar de rede, o serviço redescobre o celular e tenta o adb de novo (agora, em 5 s e em 20 s).
- **A confirmar na fase 8** (o APK compila e assina, mas não há emulador aqui): se o Android aceita a concessão, se o aviso de rede dispara com o app fechado (a Samsung restringe apps em segundo plano) e quantas vezes ele pede «confiar nesta rede».

### 8. Teste no celular e troca
- [ ] Parear, usar cada seção e trocar de Wi-Fi nos dois aparelhos, inclusive voltando à rede anterior.
- [ ] Suspender o PC, bloquear a tela e reiniciar.
- [ ] Corrigir o que aparecer e conferir a paridade.
- [x] Desinstalar o Celular Indicator, tirar as referências na barra, no `apply.py` e nos READMEs, e arquivar o repositório.

### 9. Tela do PC no celular
Detalhes em [TELA-DO-PC.md](TELA-DO-PC.md). Acrescentada em 2026-12-13, depois do plano original; é a primeira peça própria no canal com o celular (as demais usam KDE Connect e adb).
- [x] Servidor no PC, ligado e desligado pelo serviço, só para o celular pareado.
- [x] Tela no app, com gestos, teclado e escolha de monitor.
- [x] Interruptor na janela e botão no pop-up.
- [ ] Confirmar no aparelho.
- **Pronto quando:** der para ver e controlar o PC pelo celular, com o toque no lugar certo nos três monitores.

### 10. Pop-up completo e janela mais cheia
Acrescentada em 2026-12-13. Detalhes em [INTERFACE.md](INTERFACE.md).
- [x] Pop-up com as nove seções em abas, com campos que não perdem o texto.
- [x] Janela sem meia página vazia.
- [ ] Usar com o celular: responder, enviar mensagem, anexar, abrir apps pelo pop-up.

### 11. O PC no celular e a janela por função
Acrescentada em 2026-12-14.
- [x] Terminal: todos os terminais novos no `tmux`, e terminal dentro da janela.
- [x] Controle de jogo e segunda tela.
- [x] Janela com uma página por função.
- [ ] Confirmar controle e segunda tela no aparelho.

## Paridade com o Celular Indicator

- [ ] Cartão do celular e "visto por último"
- [ ] Pareamento por QR e por código, inclusive IP:porta manual
- [ ] Estados da conexão, diagnóstico, tentar de novo, esquecer celular
- [ ] Espelhamento com todas as opções (áudio, resolução, FPS, qualidade, tela apagada, tela cheia, sempre no topo, renderizador)
- [ ] Apps em janela
- [ ] Voltar, Início, Recentes, Tela, Volume, Câmera, captura, mídia, última foto
- [ ] Enviar arquivos
- [ ] Notificações em tempo real
- [ ] Ligar, atender, desligar, histórico
- [ ] SMS
- [ ] Não perturbe (inclusive junto com o do GNOME) e ponto de acesso
- [ ] Reconexão automática, limites de recursos e log
- [ ] Comando de terminal `celular`

Lacunas já conhecidas desta lista (2026-12-13) estão em [ESTADO.md](ESTADO.md).

## Riscos

- **Testar só no fim:** se o KDE Connect se comportar diferente do código lido (SMS, SFTP, área de transferência), as fases 4 e 5 podem precisar de retrabalho.
- O SFTP e o SMS dependem de permissões concedidas no app do celular.
- A conversa da chamada continua no celular.
