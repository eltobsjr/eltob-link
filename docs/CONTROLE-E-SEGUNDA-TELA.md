# Controle de jogo e segunda tela

Usar o celular pareado como controle dos jogos do PC ou como mais um monitor. Os dois ficam dentro do app e do Eltob Link.

## Controle de jogo

1. **No PC:** ligue «Controle de jogo» (janela → Controle de jogo, ou pop-up → Início ou Ajustes; cartão «O celular neste PC»). Vem desligado.
2. **No celular:** «Controle de jogo» no Início. A tela fica deitada.

- O PC vê um **controle de Xbox 360** (`Eltob Link Controle`): Steam e a maioria dos jogos o reconhecem sem configurar.
- Ele aparece quando o celular entra e some quando sai.
- Dois analógicos, direcional com diagonais, A B X Y, LB RB, LT RT, Voltar, Guia e Iniciar. **Dois toques** num analógico (segurando o segundo) apertam L3 ou R3.
- LT e RT são tudo ou nada: num jogo de corrida, o acelerador não tem meio-termo.
- Um celular por vez. Sem vibração vinda do jogo.

```
app (GamepadActivity) ── TLS, porta 1762 ── remote/link-gamepad ── /dev/uinput
```

O app manda o estado inteiro a cada mudança e uma vez por segundo. Se o PC passa 4 s sem notícia, solta tudo. Só o certificado de um aparelho pareado no KDE Connect passa. Precisa de `python3-evdev` e de acesso ao `/dev/uinput` (o `kde-connect` e o Steam já trazem a regra).

## Segunda tela

Usa o mesmo caminho da [Tela do PC](TELA-DO-PC.md), então basta «Tela e 2ª tela» ligado. No app: «Segunda tela» no Início, ou o botão «2ª tela» na Tela do PC.

- O GNOME ganha um monitor no formato do celular (até 1440 px no lado maior), à direita dos outros. A posição se muda em Configurações → Telas.
- Arraste janelas para lá. Tocar na imagem clica ali.
- Abre em tela cheia; «voltar» mostra os botões e um segundo «voltar» sai. Girar o celular recria o monitor em pé.
- Ao sair, o monitor some e as janelas voltam para os outros.
- É vídeo pela rede: serve para mensagens, música, documentação e painéis, não para jogo rápido.

## A confirmar em aparelho

- [ ] Controle: analógicos, botões juntos, deslizar entre A B X Y, reconhecimento no Steam, atraso
- [ ] Segunda tela: nitidez e tamanho das letras, toque no lugar certo, girar, sair e voltar
