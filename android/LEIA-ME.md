# App do celular (Eltob Link)

Fork do [KDE Connect Android](https://invent.kde.org/network/kdeconnect-android), a partir do commit `d59794c` (2026-12-13).
**Licença GPL** (`COPYING` e `LICENSES/`), diferente do resto do repositório.

O que é nosso: `src/main/java/org/kde/kdeconnect/ui/eltob/` (inclui a tela do PC, `Remote*.kt`), o tema, o ícone, o nome, o identificador e a assinatura.

Compilar, da raiz do repositório: `make apk`. A chave fica em `~/.local/share/eltob-link-dev/` (fora do repositório).

O histórico do KDE usado para trazer atualizações está em `~/.local/share/eltob-link-dev/kdeconnect-upstream.git`.

## Código de terceiros

`src/main/java/com/termux/`: `terminal-emulator` e `terminal-view` do [Termux](https://github.com/termux/termux-app) v0.118.3, Apache 2.0 (`LICENSES/Apache-2.0.txt`). Mudanças: `TerminalSession` troca bytes pela rede em vez de abrir um processo, `JNI.java` saiu e o `R` é o do app.
