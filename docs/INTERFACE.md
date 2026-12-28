# Interface no PC

Duas telas sobre o mesmo serviço D-Bus: o **pop-up** da barra, para o que se faz de passagem, e a **janela**, para o resto. Nenhuma guarda estado próprio.

## Painel da barra (440 px)

Cabeçalho do celular, nove ícones de aba, o nome da aba, o conteúdo (rola) e «Abrir janela», que abre na mesma aba.

| Aba | Conteúdo |
|---|---|
| Início | bateria, sinal, atalhos, mídia do celular, «O celular neste PC» (com «Som do celular aqui»), último aviso |
| Avisos | notificações, com responder e dispensar |
| Mensagens | conversas e a conversa aberta, com envio e anexo |
| Ligar | teclado, ligar, atender, desligar, histórico e contatos |
| Fotos | até 12 recentes |
| Arquivos | enviar, abrir os arquivos do celular, recebidos |
| Apps | busca e apps para abrir em janela |
| Tela | espelhar, navegação e volume, captura, câmera, ponto de acesso, não perturbe |
| Ajustes | «O celular neste PC», sincronização e o estado dos dois canais; o resto fica na janela |

**Espelhar aqui** (aba Tela) abre a tela do celular no lugar do pop-up: a janela do `scrcpy` sem borda, sempre por cima, com o nome e Voltar/Início/Recentes desenhados em volta pela extensão (`dock.js`). Não é uma janela dentro do pop-up: o pop-up do Shell fica acima de qualquer janela e roubaria os cliques. «Em janela» é o espelhamento de antes; só um dos dois por vez. O painel some na visão geral e ao minimizar, e fica acima de janelas em tela cheia só enquanto o Shell permitir.

Sem o celular ao alcance, as abas somem e ficam o motivo e o botão para resolver.

## Janela (1100×700)

À esquerda, sempre à vista: o cartão do celular (nome, rede, bateria, «Enviar» e «Tocar») e o menu, uma página por função. O número em «Notificações» são os avisos; nas quatro páginas de «PC no celular», o 1 marca que o celular está usando aquilo agora. Desenho: https://claude.ai/artifact/KCDWjBD2AVGm8LEzT6Ucsj.

| Grupo | Página | Conteúdo |
|---|---|---|
| Celular no PC | Início | para ver, recebidos, música, fotos recentes, ações rápidas |
| | Mensagens | conversas SMS e a conversa aberta |
| | Notificações | responder, dispensar (uma ou todas), «Todas» ou «Por app» |
| | Chamadas | teclado, histórico e contatos |
| | Fotos | a grade e a foto escolhida: abrir, salvar no PC, copiar |
| | Arquivos | enviar, abrir os do celular, recebidos |
| | Apps | busca e apps para abrir em janela |
| | Tela do celular | prévia do estado, espelhar em janela ou aqui na barra, abertas, qualidade |
| | Controles | navegação, volume, captura, mídia, não perturbe, ponto de acesso, área de transferência |
| PC no celular | Tela e 2ª tela | o acesso, espelhar × estender, Tailscale, posição do monitor |
| | Controle de jogo | o acesso, quem está jogando, passo a passo, teste dos botões |
| | Terminal | o acesso, «Todos os terminais», sessões e a escolhida dentro da janela |
| | Caixa de som | o acesso, quem está tocando e o atraso, «Tocar aqui» para o som do celular, a conexão |
| (embaixo) | Ajustes | Conexão, Sincronização, Espelhamento, Proteções |

Os nomes das abas do pop-up e os antigos (`conversas`, `celular`, `pc`) continuam valendo em `--page`: `model.route` leva cada um à página certa.

O teste dos botões lê `GamepadState`, que o `link-gamepad` publica quando um botão muda (o analógico, até 10 vezes por segundo); o pop-up ignora essa propriedade. O mesmo vale para `SpeakerState`, o atraso da caixa de som.

## No código

| Arquivo | O que tem |
|---|---|
| `extension/extension.js` | indicador, abas, redesenho, rascunhos, área de transferência |
| `extension/tabs.js` | o conteúdo de cada aba (`PANES`) |
| `extension/widgets.js` | botão, cartão, linha, avatar, interruptor |
| `extension/dock.js` | «Espelhar aqui»: posiciona a janela do `scrcpy` e desenha o painel em volta |
| `extension/model.js` | regras sem GNOME, testadas com node |
| `app/link_app/pages*.py` | as páginas da janela; `pages_desk.py` tem Apps, Tela do celular e Controles; `pages_hub.py`, as abas de Ajustes e «PC no celular» |
| `app/link_app/widgets.py` | as peças da janela |

Para mexer numa aba do pop-up:

- cada aba declara em `keys` as propriedades do serviço que a redesenham; o corpo só é refeito quando uma delas muda;
- campo de texto se cria com `ui.field(chave, …)`: o rascunho, o foco e o cursor sobrevivem ao redesenho;
- lista filtrada por um campo se refaz sozinha (`searchable`), sem recriar o campo;
- miniaturas vêm de `ui.thumbnail`, que carrega fora do laço do GNOME e pede só a altura (pedindo os dois lados a foto estica).

`tests/rig/rig.sh <pasta>` captura cada aba e cada página num GNOME isolado, e confere que o texto digitado no pop-up sobrevive ao redesenho. A extensão nova só carrega na sessão real depois de sair e entrar.
