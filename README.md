<div align="center">

# Eltob Link

**O celular Android dentro do GNOME, e o PC dentro do celular.** Notificações, mensagens, chamadas, fotos, arquivos, tela espelhada, terminal, segunda tela e controle de jogo, com um app próprio e a mesma cara dos dois lados.

![GNOME](https://img.shields.io/badge/GNOME-Shell-8aadf4?style=flat-square&labelColor=1e2030)
![Android](https://img.shields.io/badge/Android-app_pr%C3%B3prio-a6da95?style=flat-square&labelColor=1e2030)
![KDE Connect](https://img.shields.io/badge/sobre-KDE_Connect-b7bdf8?style=flat-square&labelColor=1e2030)
![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT_%2B_GPL-eed49f?style=flat-square&labelColor=1e2030)

</div>

> **In English:** Eltob Link brings your Android phone into GNOME: notifications, SMS, calls, files, photos, apps and screen mirroring on the PC; PC screen and sound, terminal, second monitor, game controller and remote control on the phone. It ships a Python D-Bus service, a GNOME Shell extension, a GTK4 app and its own Android app (a fork of KDE Connect). The interface and documentation are in Portuguese. Not affiliated with KDE.

## No PC

<p align="center"><img src="docs/img/janela.png" width="820" alt="Janela do Eltob Link na página Início, com o menu dividido em «Celular no PC» e «PC no celular»"></p>

| Pop-up da barra | Janela: mensagens |
|---|---|
| <img src="docs/img/popup.png" width="260" alt="Pop-up com nove abas; na imagem, bateria, sinal, atalhos, música e os acessos do celular ao PC"> | <img src="docs/img/mensagens.png" width="560" alt="Página de mensagens, com conversa aberta"> |

A **janela** tem uma página por função. O **pop-up** da barra tem o essencial em nove abas, para responder, discar ou espelhar sem abrir nada. Detalhes em [docs/INTERFACE.md](docs/INTERFACE.md).

## No celular

<p align="center">
<img src="docs/img/celular-inicio.png" width="260" alt="Início do app: tela do PC, segunda tela, mouse e teclado, controle de jogo, terminal">
&nbsp;&nbsp;
<img src="docs/img/celular-controle.png" width="260" alt="Controle: touchpad, botões e mídia do PC">
</p>

<sub>As capturas da janela e do pop-up usam um celular simulado; nomes e mensagens são inventados.</sub>

## Tudo o que faz

A coluna «Precisa» diz o que vai além do pareamento normal. **Wi-Fi** é a Depuração por Wi-Fi do Android.

### O celular no PC

| Função | O que dá para fazer | Precisa |
|---|---|---|
| Início | o que chegou: avisos, mensagens, recebidos, música, fotos recentes e ações rápidas | |
| Notificações | ler, responder, dispensar uma ou todas, ver por app | |
| Mensagens (SMS) | conversas com contatos e fotos, responder, começar conversa, anexos | |
| Chamadas | teclado, ligar, atender, desligar, histórico e contatos (a conversa continua no celular) | Wi-Fi |
| Fotos | as mais recentes: abrir, salvar em `Imagens/Eltob Link`, copiar | |
| Arquivos | enviar arrastando ou escolhendo, mandar o link copiado, abrir os arquivos do celular no gerenciador, lista dos recebidos (vão para Downloads) | |
| Apps | abrir um app do celular numa janela do PC | Wi-Fi |
| Tela do celular | espelhar numa janela ou «aqui na barra», com resolução, quadros, qualidade e áudio ajustáveis | Wi-Fi |
| Controles | Voltar, Início, Recentes, volume, mudo, ligar a tela, captura, câmera, última foto, ponto de acesso, Não perturbe | Wi-Fi |
| Música | ver e controlar o que toca no celular | |
| Área de transferência | colar no celular o que foi copiado, ou enviar sozinho (senhas marcadas ficam de fora) | |
| Encontrar, bateria e sinal | fazer o celular tocar; bateria, rede e sinal na barra | |
| Não perturbe junto | o celular acompanha o Não perturbe do PC | Wi-Fi |

### O PC no celular

| Função | O que dá para fazer | Precisa |
|---|---|---|
| Tela do PC | ver e controlar, em três modos (toque, trackpad, mouse), escolher o monitor, zoom, teclado e **som** ([guia](docs/TELA-DO-PC.md)) | ligar no PC |
| Segunda tela | o PC ganha um monitor do formato do celular, como extensão da área de trabalho ([guia](docs/CONTROLE-E-SEGUNDA-TELA.md)) | ligar no PC |
| Controle de jogo | o celular vale como um controle de Xbox 360; a janela do PC mostra um teste dos botões ([guia](docs/CONTROLE-E-SEGUNDA-TELA.md)) | ligar no PC |
| Terminal | as sessões do `tmux` no app, com digital ou PIN, mesmo com o PC bloqueado; opção de abrir **todos** os terminais novos no `tmux` ([guia](docs/TERMINAL.md)) | ligar no PC |
| Caixa de som | o som do PC sai no celular, ou o do celular no PC, por USB, Wi-Fi ou Bluetooth ([guia](docs/CAIXA-DE-SOM.md)) | ligar no PC |
| Mouse e teclado | touchpad, botões e digitação no PC | |
| Música do PC | ver e controlar o que toca | |
| Enviar para o PC | arquivos, fotos, links, texto e o que está copiado | |
| Mais | tocar o PC, controle de apresentação, executar comandos cadastrados, ping, bateria do PC | |

No próprio PC, a janela também mostra e abre os terminais («Terminal»), dentro dela ou no terminal do sistema.

### Para não dar trabalho

- **Pareamento guiado** (QR code ou código) e **diagnóstico** do que estiver quebrado: rede, firewall, adb.
- **Depuração por Wi-Fi que se religa sozinha** quando o celular troca de rede.
- **Fora de casa** pelo Tailscale: a janela mostra o endereço para adicionar no app.
- **Proteções do espelhamento:** só a GPU integrada, teto de memória e CPU, vigia contra travamento.

### O que o celular pode fazer no PC é escolha sua

Tela do PC com segunda tela, controle de jogo, terminal e caixa de som têm cada um o seu interruptor, todos **desligados de fábrica**; desligados, nada escuta. Ligados, só entra um aparelho pareado. Veja [SECURITY.md](SECURITY.md).

## Como funciona

```
 PC                                                      Celular
 ícone + pop-up (GJS) ─┐
                       ├─ D-Bus ─ serviço ─┬─ kdeconnectd ══ Wi-Fi ══ app Eltob Link
 janela (GTK4 + Adw) ──┘                   ├─ adb / scrcpy ═════════ Depuração por Wi-Fi
                                           ├─ link-remote ══════════ tela do PC e 2ª tela (TLS, porta 1764)
                                           ├─ link-terminal ════════ terminal (TLS, porta 1763)
                                           ├─ link-gamepad ═════════ controle de jogo (TLS, porta 1762)
                                           └─ link-speaker ═════════ caixa de som (TLS, porta 1761, ou Bluetooth)
```

São dois canais principais. O **KDE Connect** é obrigatório. A **Depuração por Wi-Fi** é opcional e só é precisa para espelhar a tela, abrir apps e ler o histórico de ligações.

## Instalação

Testado em Fedora com GNOME (Wayland) e um Galaxy A36.

### 1. PC

Além do GNOME: `kde-connect` e `python3-gobject`; para espelhar a tela, `adb` (`android-tools`) e [scrcpy](https://github.com/Genymobile/scrcpy); `zenity` para escolher arquivos pelo pop-up; e o Android SDK para compilar o app.

O app é assinado com uma chave sua, que fica fora do repositório. Crie antes de compilar e guarde uma cópia: sem ela não se atualiza o app por cima.

```bash
mkdir -p ~/.local/share/eltob-link-dev && cd ~/.local/share/eltob-link-dev
(umask 077; openssl rand -hex 24 > app.pass)
keytool -genkeypair -keystore app.keystore -storepass:file app.pass -keypass:file app.pass \
  -alias link -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=Eltob Link"
```

```bash
sudo dnf install kde-connect python3-gobject android-tools zenity
sudo firewall-cmd --permanent --add-service=kdeconnect && sudo firewall-cmd --reload
git clone https://github.com/eltobsjr/eltob-link && cd eltob-link
make apk        # compila o app do celular (precisa do Android SDK)
./install.sh    # instala serviço, janela e extensão, sem sudo
```

Saia e entre na sessão e ligue o ícone:

```bash
gnome-extensions enable link@eltobsjr.github.io
```

> Não use junto com o GSConnect: os dois disputam a porta 1716.

### 2. Celular

Instale o APK de `android/build/outputs/apk/release/`, abra o app, toque no seu PC e libere as permissões.

### 3. Tela espelhada (opcional)

Ligue a **Depuração por Wi-Fi** nas opções de desenvolvedor e, na janela do PC, vá em **Ajustes → Parear**. Em **Ajustes → «Instalar no celular»**, o PC dá ao app a permissão de religar a depuração.

### 4. O PC no celular (opcional)

```bash
sudo dnf install pipewire-gstreamer gstreamer1-plugin-openh264   # tela do PC e segunda tela
sudo dnf install python3-evdev                                   # controle de jogo
sudo dnf install tmux vte291-gtk4                                # terminal (o vte é o terminal dentro da janela)
sudo dnf install pipewire-utils pulseaudio-utils opus            # caixa de som
```

Na janela, em **PC no celular**, ligue o que quiser usar; no app, está tudo na tela Início.

## Desenvolvimento

| Comando | Faz |
|---|---|
| `make check` | sintaxe e contraste das cores |
| `make lint` | padrão do código Python (`ruff`) |
| `make test` | testes com KDE Connect e adb falsos, num D-Bus privado |
| `make apk` | compila o app do celular |
| `tests/rig/rig.sh <pasta>` | capturas num GNOME Shell isolado |

```
extension/  ícone e pop-up (GNOME Shell)      service/  serviço D-Bus
app/        janela (GTK4 + libadwaita)        adb/      pareamento, tela e ações
android/    app do celular                    tests/    testes e capturas
remote/     tela, terminal e controle no celular   scripts/  cores e instalação
```

Para contribuir, leia [CONTRIBUTING.md](CONTRIBUTING.md). Falha de segurança: [SECURITY.md](SECURITY.md).

> Projeto pessoal e novo: parte das funções ainda não foi exercitada em uso real.

## Créditos e licença

Feito sobre o [KDE Connect](https://kdeconnect.kde.org/), da comunidade KDE. Este projeto não é oficial nem afiliado ao KDE.

- **`android/`** é um fork do [KDE Connect Android](https://invent.kde.org/network/kdeconnect-android) e segue a **GPL** ([`android/COPYING`](android/COPYING)).
- **O restante** é **MIT** ([`LICENSE`](LICENSE)). No PC, o KDE Connect é usado por D-Bus, sem código dele aqui.
