# Interface no PC

Duas telas sobre o mesmo serviço D-Bus: o **pop-up** da barra, para o que se faz de passagem, e a **janela**, para o resto. Nenhuma guarda estado próprio.

## Pop-up (340 px)

Cabeçalho do celular, nove ícones de aba, o nome da aba, o conteúdo (rola) e «Abrir janela», que abre na mesma aba.

| Aba | Conteúdo |
|---|---|
| Início | bateria, sinal, atalhos, mídia do celular, «O celular neste PC», último aviso |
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

À esquerda, sempre à vista: o cartão do celular (nome, rede, bateria, sinal, «Enviar» e «Tocar») e o menu. O número em «Conversas» são os avisos; em «Este PC», quem está usando o PC pelo celular.

| Seção | Conteúdo |
|---|---|
| Início | o que chegou: para ver e recebidos; música, fotos recentes e ações rápidas |
| Conversas | Tudo (SMS, avisos e ligações por hora), SMS, Avisos, Ligações |
| Arquivos e fotos | enviar e recebidos; as fotos mais recentes |
| Celular | espelhar e comandos à esquerda; apps, ponto de acesso e não perturbe à direita |
| Este PC | «O celular neste PC» (tela e 2ª tela, controle, terminal, todos os terminais), Tailscale, sessões do `tmux` («Ver aqui» ou separado) |
| Ajustes | pareamento, diagnóstico, sincronização, qualidade da tela e proteções |

Os nomes das abas do pop-up continuam valendo em `--page`: `model.route` leva cada um à seção e à parte certas.

## No código

| Arquivo | O que tem |
|---|---|
| `extension/extension.js` | indicador, abas, redesenho, rascunhos, área de transferência |
| `extension/tabs.js` | o conteúdo de cada aba (`PANES`) |
| `extension/widgets.js` | botão, cartão, linha, avatar, interruptor |
| `extension/dock.js` | «Espelhar aqui»: posiciona a janela do `scrcpy` e desenha o painel em volta |
| `extension/model.js` | regras sem GNOME, testadas com node |
| `app/link_app/pages*.py` | as páginas da janela; `pages_hub.py` tem as seções com partes, «Celular» e «Este PC» |
| `app/link_app/widgets.py` | as peças da janela |

Para mexer numa aba do pop-up:

- cada aba declara em `keys` as propriedades do serviço que a redesenham; o corpo só é refeito quando uma delas muda;
- campo de texto se cria com `ui.field(chave, …)`: o rascunho, o foco e o cursor sobrevivem ao redesenho;
- lista filtrada por um campo se refaz sozinha (`searchable`), sem recriar o campo;
- miniaturas vêm de `ui.thumbnail`, que carrega fora do laço do GNOME e pede só a altura (pedindo os dois lados a foto estica).

`tests/rig/rig.sh <pasta>` captura cada aba e cada página num GNOME isolado, e confere que o texto digitado no pop-up sobrevive ao redesenho. A extensão nova só carrega na sessão real depois de sair e entrar.
