<div align="center">

# Eltob Link

**O celular Android dentro do GNOME.** Notificações, mensagens, fotos, arquivos, tela espelhada e controle remoto, com um app próprio no celular e a mesma cara dos dois lados.

![GNOME](https://img.shields.io/badge/GNOME-Shell-8aadf4?style=flat-square&labelColor=1e2030)
![Android](https://img.shields.io/badge/Android-app_pr%C3%B3prio-a6da95?style=flat-square&labelColor=1e2030)
![KDE Connect](https://img.shields.io/badge/sobre-KDE_Connect-b7bdf8?style=flat-square&labelColor=1e2030)
![Licença](https://img.shields.io/badge/licen%C3%A7a-MIT_%2B_GPL-eed49f?style=flat-square&labelColor=1e2030)

</div>

> **In English:** Eltob Link brings your Android phone into GNOME: notifications, SMS, files, photos and screen mirroring on the PC; PC screen, sound, terminal and remote control on the phone. It ships a Python D-Bus service, a GNOME Shell extension, a GTK4 app and its own Android app (a fork of KDE Connect). The interface and documentation are in Portuguese. Not affiliated with KDE.

## No PC

| Pop-up da barra | Janela |
|---|---|
| <img src="docs/img/popup.png" width="300" alt="Pop-up com as nove abas da janela; na imagem, bateria, sinal, atalhos, música e avisos"> | <img src="docs/img/janela.png" width="520" alt="Janela do Eltob Link na página Início"> |

O pop-up tem as nove seções da janela, em abas: dá para responder aviso, mandar mensagem, discar, ver fotos, abrir apps e espelhar sem abrir nada. Detalhes em [docs/INTERFACE.md](docs/INTERFACE.md).

<p align="center"><img src="docs/img/mensagens.png" width="628" alt="Página de mensagens, com conversa aberta"></p>

## No celular

<p align="center">
<img src="docs/img/celular-inicio.png" width="260" alt="Início do app: atalhos, depuração por Wi-Fi e mais ações">
&nbsp;&nbsp;
<img src="docs/img/celular-controle.png" width="260" alt="Controle: touchpad, botões e mídia do PC">
</p>

<sub>As capturas do PC usam um celular simulado; nomes e mensagens são inventados.</sub>

## O que faz

- **Notificações** do celular no PC, com resposta.
- **SMS e contatos**: ler, responder e começar conversa.
- **Fotos e arquivos** do celular, e envio nos dois sentidos.
- **Tela espelhada**, ao lado da barra ou em janela, e apps do celular em janela (via [scrcpy](https://github.com/Genymobile/scrcpy)).
- **Controle do PC** pelo celular: touchpad, teclado e mídia.
- **Tela do PC no celular** (experimental, só GNOME): ver, ouvir e controlar o PC, com o mesmo pareamento. Desligado de fábrica. Veja [docs/TELA-DO-PC.md](docs/TELA-DO-PC.md).
- **Terminal no celular**: os terminais do PC (sessões do `tmux`) no app, com digital ou PIN. Desligado de fábrica. Veja [docs/TERMINAL.md](docs/TERMINAL.md).
- **Segunda tela e controle de jogo**: o celular vira mais um monitor do GNOME, ou um controle de Xbox 360 para os jogos do PC. Veja [docs/CONTROLE-E-SEGUNDA-TELA.md](docs/CONTROLE-E-SEGUNDA-TELA.md).
- **Área de transferência**, fazer o celular (ou o PC) tocar, bateria e sinal.
- **Depuração por Wi-Fi que se religa sozinha** quando o celular troca de rede.

## Como funciona

```
 PC                                                      Celular
 ícone + pop-up (GJS) ─┐
                       ├─ D-Bus ─ serviço ─┬─ kdeconnectd ══ Wi-Fi ══ app Eltob Link
 janela (GTK4 + Adw) ──┘                   ├─ adb / scrcpy ═════════ Depuração por Wi-Fi
                                           └─ link-remote ══════════ tela do PC (TLS, porta 1764)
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

### 4. Tela do PC no celular (opcional)

```bash
sudo dnf install pipewire-gstreamer gstreamer1-plugin-openh264
```

Na janela, em **Este PC**, ligue **Acesso pelo celular**; no app, toque em **Tela do PC**. Gestos, segurança e limites em [docs/TELA-DO-PC.md](docs/TELA-DO-PC.md).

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
