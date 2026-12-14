# Como contribuir

Obrigado pelo interesse. O projeto é escrito em português (interface, comentários e documentação).

## Antes de abrir um pull request

```bash
make check   # sintaxe e contraste das cores (precisa do node)
make lint    # ruff
make test    # KDE Connect e adb falsos, num D-Bus privado; não toca no seu celular
make apk     # só se mexer em android/
```

Para mudanças grandes, abra uma issue antes.

## Padrões

- **Python:** `ruff`, linhas de até 140 (`pyproject.toml`).
- **GJS:** módulos ES; lógica sem GNOME vai em `extension/model.js`, que é testado com `node`.
- **Cores:** nenhum hex nos modelos de CSS; use os tokens de `scripts/palettes.json`.
- **Android:** o que é nosso fica em `ui/eltob/`. Não reformate o código herdado do KDE nem do Termux.
- **Testes:** nunca falam com a sessão nem com o celular reais.
- **Privacidade:** nada de IP, número de série, contato ou captura de tela reais no repositório.

## Licença

Contribuições entram sob a licença da parte alterada: GPL em `android/`, MIT no resto.
