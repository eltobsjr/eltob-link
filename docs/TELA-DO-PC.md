# Tela do PC no celular

Ver e controlar o PC pelo app do Eltob Link. Experimental, só GNOME (Wayland). Situação dos testes no fim.

## Como usar

1. **No PC**, ligue o acesso: janela → Este PC → «Acesso pelo celular», ou o interruptor «Acesso pelo celular» no pop-up (abas Início e Ajustes). Vem desligado e fica como você deixar, inclusive depois de reiniciar.
2. **No celular**, toque em «Tela do PC» (tela inicial) ou «Ver a tela do PC» (aba Controle).

Os dois precisam estar pareados no KDE Connect e se enxergar pela rede. Não há outro pareamento.

### Os três modos

| Modo | A tela | O ponteiro |
|---|---|---|
| **Toque** | cheia | vai aonde você toca |
| **Trackpad** | em cima (deitado: à esquerda), com o mesmo trackpad da aba Controle ao lado | o trackpad move; tocar na imagem também clica ali |
| **Mouse** | cheia | arrastar na imagem move o ponteiro |

| Gesto | Na imagem, modo toque ou trackpad | No trackpad, ou na imagem no modo mouse |
|---|---|---|
| Toque | clica onde tocou | clica onde está o ponteiro |
| Um dedo arrastando | rola | move o ponteiro |
| Segurar | botão direito | botão direito |
| Segurar e arrastar | arrasta (janelas, seleção) | arrasta |
| Toque com dois dedos | botão direito | botão direito |
| Dois dedos arrastando | rola (ou move a imagem ampliada) | rola |
| Afastar ou juntar dois dedos | zoom de 1x a 4x | zoom (só na imagem) |

«Botão esquerdo» e «Botão direito», no trackpad, ficam apertados enquanto o dedo estiver neles: segure um e mova com o outro dedo para arrastar.

### Telas

Com mais de um monitor aparece uma barra com um botão por tela e **Todas**, que mostra o desktop inteiro na disposição real. Os nomes vêm do PC («Notebook» para a tela embutida; nas outras, marca e tamanho, como «LG 23"») e a lista se atualiza se um monitor for ligado ou desligado durante o uso. O app lembra a escolha.

O botão **2ª tela** cria um monitor a mais só para o celular: ver [CONTROLE-E-SEGUNDA-TELA.md](CONTROLE-E-SEGUNDA-TELA.md).

### Barras

Em cima: fechar, os três modos, **Som** (o que toca no PC passa a tocar também no celular; vem desligado e o app lembra) e o teclado (⌨ abre o teclado do celular). Embaixo: Ctrl, Alt, Shift (valem para a próxima tecla ou clique), Super, Esc, Tab e setas.

## Como funciona

```
app (RemoteActivity) ── TLS 1.2, porta 1764 ── remote/link-remote ─┬─ Mutter ScreenCast ─ PipeWire ─ GStreamer ─ H.264
   MediaCodec <─ vídeo e som                                             └─ Mutter RemoteDesktop <─ mouse e teclado
                                                   ▲
                                        eltob-linkd liga e desliga
```

| Peça | Arquivo |
|---|---|
| Captura, codificação e servidor | `remote/link-remote` |
| Protocolo, confiança e tradução da entrada (testável sem GNOME) | `remote/remote_lib.py` |
| Liga e desliga, propriedade D-Bus `Remote` | `service/link_service/remote.py` |
| Conexão e decodificador no app | `android/.../ui/eltob/RemoteLink.kt` |
| Som no app | `android/.../ui/eltob/RemoteSound.kt` |
| Tela e gestos no app | `android/.../ui/eltob/RemoteActivity.kt` |

### Protocolo

Cada mensagem é `[1 byte: tipo][4 bytes: tamanho, big-endian][conteúdo]`.

| Tipo | Sentido | Conteúdo |
|---|---|---|
| `C` | PC → celular | JSON `{width, height, monitor, monitors: [{name, label}]}`; chega no começo e a cada troca. `monitor` é o conector ou `all` |
| `V` | PC → celular | 1 byte (quadro-chave) + um quadro H.264 Annex B |
| `A` | PC → celular | um pacote Opus (48 kHz estéreo, 20 ms); só depois do pedido |
| `E` | PC → celular | JSON `{text}`, antes de o PC encerrar |
| `I` | celular → PC | JSON de um evento, até 64 KiB: `move`, `rel`, `button`, `scroll`, `key`, `text`, `monitor`, `audio` (`{"t":"audio","on":true}`) |

Se o celular não dá conta, o PC descarta os quadros atrasados e pede um quadro-chave; o som atrasado (mais de 300 ms) também cai. Um celular por vez: a conexão nova derruba a anterior.

### Codificador

Usa o primeiro que existir e iniciar: `nvh264enc` (NVIDIA, 60 fps), `vah264enc` (Intel/AMD, 60 fps), `openh264enc` (software, 30 fps). Vídeo com até 1920 px de largura.

### Bitrate

O máximo é 12 Mbps na GPU e 8 Mbps em software. A cada segundo o PC olha quanto os quadros esperaram para sair: mais de 150 ms (ou descarte) corta 30%; três segundos abaixo de 50 ms sobem 15%. O piso é 15% do máximo (`Bitrate` em `remote_lib.py`). Para o atraso aparecer nessa fila, o kernel só segura 64 KiB sem enviar (`TCP_NOTSENT_LOWAT`).

O `openh264enc` precisa de `enable-frame-skip=true`: sem isso passa muito do bitrate pedido (medido: 6,4 Mbps pedindo 1,5).

Para a NVIDIA: `sudo dnf install gstreamer1-plugins-bad-freeworld` (RPM Fusion). Na Intel, o `libva-intel-media-driver` do Fedora não codifica H.264.

### Todas as telas

`RecordArea` sobre o retângulo que envolve os monitores (`RecordMonitor` para um só), então telas em pé e posições diferentes saem certas; o que não é coberto por monitor nenhum fica vazio. O vídeo é reduzido a 1920 px de largura, então a letra fica menor: use o zoom.

`MonitorsChanged` do Mutter recria a captura. Como ele pode encerrar a sessão antes de avisar, o servidor espera um instante antes de dizer ao celular que o compartilhamento acabou.

## Segurança

Quem passa daqui controla o PC, então:

- **Desligado de fábrica.** Desligado, nada escuta na porta.
- **Só o celular pareado.** O servidor usa o certificado do KDE Connect e exige o certificado de um aparelho de `~/.config/kdeconnect/trusted_devices`. A lista é lida a cada conexão: desparear vale na hora. O app, por sua vez, só aceita o certificado do PC pareado.
- **Visível.** O GNOME mostra o indicador de compartilhamento enquanto alguém vê; o pop-up e a janela dizem quem é.
- **Bloqueio respeitado.** Com o PC bloqueado o GNOME encerra a sessão, e nada contorna isso.
- Não há diálogo de permissão a cada conexão: ligar o ajuste é a permissão.

A porta 1764 está na faixa que o serviço `kdeconnect` do firewalld já libera. Fora de casa, use uma VPN como o Tailscale; não abra a porta no roteador.

## Por que não usar um projeto pronto

A decisão (2026-12-13) foi ter o recurso dentro do app e do Eltob Link, sem instalar outro app.

| Alternativa | Por que ficou de fora |
|---|---|
| Sunshine + Moonlight | muito fluido, mas são dois programas à parte |
| GNOME Remote Desktop + cliente RDP | exige outro app no celular |
| RustDesk | outro app; no Wayland pede permissão no PC |
| Portal `ScreenCast`/`RemoteDesktop` | diálogo na tela do PC, sem ninguém para aceitar |

## Descobertas

- O **primeiro movimento absoluto** de uma sessão nova do Mutter perde o eixo X; o servidor o envia duas vezes.
- O Mutter **só digita teclas que existem no layout ativo**. «é» vai como tecla morta + «e»; um layout sem teclas mortas perde os acentos.
- Sem `keepalive-time` no `pipewiresrc`, tela parada não gera quadro.
- O GNOME sem tela (`--headless`) não troca o layout do teclado sem IBus: acentos não se testam ali.

## O que falta

- Área de transferência (a do KDE Connect continua valendo) e entrar com o PC bloqueado.
- HEVC: este PC não tem codificador para isso. Ponteiro desenhado no celular: o `pipewiresrc` não entrega a posição.
- A interface de três modos ainda não foi vista num aparelho.
- Começar a conexão fora da rede local (hoje o endereço vem da ligação do KDE Connect).

## Testes

`tests/test_remote.py` cobre o protocolo, os nomes e o retângulo das telas, a recusa de certificado não pareado, o descarte de quadros e de som, o ajuste do bitrate e o liga e desliga.

Num GNOME isolado com um celular simulado: vídeo, ponteiro, teclado sem acentos, recusa de intruso, três telas (uma em pé), «Todas» e desligar uma tela durante o uso.

Em aparelho, **ainda não confirmado**:

- [ ] Imagem e fluidez
- [ ] Som: ouvir, ligar e desligar, atraso em relação à imagem, trocar a saída do PC
- [ ] Rede ruim (Tailscale no 4G): a imagem piora em vez de atrasar
- [ ] Toque no lugar certo, nos três monitores e em «Todas»
- [ ] Os três modos, em pé e deitado
- [ ] Ligar e desligar um monitor durante o uso
- [ ] Segurar, arrastar, zoom e rolagem
- [ ] Teclado, acentos e «ç»
- [ ] Trocar de tela pela barra
- [ ] Bloquear o PC durante o uso
- [ ] Codificação pela NVIDIA
