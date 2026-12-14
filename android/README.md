# App do celular (Eltob Link)

Fork do [KDE Connect Android](https://invent.kde.org/network/kdeconnect-android), a partir do commit `d59794c`. **Não é o app oficial do KDE** nem está em loja: compile o seu (instruções no [README principal](../README.md)). Problemas deste app vão para as [issues deste repositório](https://github.com/eltobsjr/eltob-link/issues), não para o KDE.

**Licença GPL** (`COPYING` e `LICENSES/`), diferente do resto do repositório.

## O que é nosso

`src/main/java/org/kde/kdeconnect/ui/eltob/` (inclui a tela do PC, `Remote*.kt`, e o terminal, `Terminal*.kt`), o tema, o ícone, o nome, o identificador e a assinatura. O resto vem do KDE e não é reformatado aqui, para continuar fácil trazer as atualizações deles.

## Compilar

Da raiz do repositório: `make apk`. A chave de assinatura fica em `~/.local/share/eltob-link-dev/` (fora do repositório).

## Código de terceiros

`src/main/java/com/termux/`: `terminal-emulator` e `terminal-view` do [Termux](https://github.com/termux/termux-app) v0.118.3, Apache 2.0 (`LICENSES/Apache-2.0.txt`). Mudanças: `TerminalSession` troca bytes pela rede em vez de abrir um processo, `JNI.java` saiu e o `R` é o do app.
