# Caixa de som

O som do PC sai no celular, ou o do celular sai no PC. Um sentido por vez: com os dois ligados, o som daria voltas.

## Som do PC no celular

1. **No PC:** ligue «Caixa de som» (janela → Caixa de som, ou pop-up → Início ou Ajustes; cartão «O celular neste PC»). Vem desligado.
2. **No celular:** «Caixa de som» no Início → «Começar».

- O PC ganha uma **saída de som com o nome do celular**, que vira a padrão: ele fica mudo e o celular toca. Ao parar, a saída de antes volta. O volume do GNOME vale nela.
- Continua com a tela apagada ou outro app aberto; a notificação tem «Parar».
- Se a conexão cair, a saída espera 5 s antes de o som voltar ao PC, e o app tenta de novo por 2 minutos.
- Um celular por vez.

## Som do celular no PC

Na janela, «Tocar aqui»; no pop-up, «Som do celular aqui»; no app, «Tocar no PC» (este último pede a «Caixa de som» ligada no PC). O celular fica mudo.

- Por USB ou Wi-Fi quem leva o som é o `scrcpy`, sem imagem. Precisa de Android 11 ou mais novo e da depuração ligada.
- Por Bluetooth o PC funciona como uma caixa comum (A2DP). Se o Bluetooth do PC estava desligado, ele é ligado e depois desligado.

## Conexões

«Automática» tenta USB, depois Wi-Fi, depois Bluetooth. A escolha do app vale para o som do PC no celular; a da janela, para o do celular no PC.

| Conexão | Atraso esperado | Precisa |
|---|---|---|
| USB | o menor | cabo e Depuração USB |
| Wi-Fi | baixo; melhor em 5 GHz e perto do roteador | mesma rede (e Depuração por Wi-Fi para o som do celular no PC) |
| Bluetooth | o maior; serve para música, não para jogo ou vídeo | aparelhos pareados no Bluetooth; para o som do PC no celular, uma conexão anterior por Wi-Fi ou USB |

**O atraso ainda não foi medido em aparelho.** Só a parte do PC, num teste local: 9 a 18 ms. A ordem acima é o que se espera do desenho. Zero não existe: sempre há o buffer de áudio e a rede. Enquanto toca, o app mostra uma estimativa (ida e volta da rede, buffer e saída do Android), que não é uma medição do som no ar.

## Como funciona

```
saída virtual (saída nula do PipeWire + pw-record) ── remote/link-speaker ─┬─ TLS, porta 1761 (Wi-Fi, ou USB por adb reverse) ─ PCM ══ app (SpeakerService)
                                                  └─ Bluetooth RFCOMM ─ Opus ════════════════════════════════ app
som do celular ── scrcpy --no-video, ou Bluetooth A2DP ── saída de som do PC
```

- **Por rede e USB:** só o certificado de um aparelho pareado no KDE Connect passa. O som vai cru: 48 kHz, 16 bits, estéreo.
- **Por Bluetooth:** o PCM não cabe, então vai em Opus. Na conexão TLS o celular recebe uma senha, presa ao certificado dele, e a mostra ao chegar por Bluetooth. Desparear no KDE Connect fecha também esta porta. As senhas ficam em `~/.config/eltob-link/speaker.json`, só para o dono.
- **Atraso que não se acumula:** o PC descarta o som que a rede não levou a tempo. O app guarda o mínimo que não falha (`Drift`): aumenta a folga quando o som falta, diminui na calma e compensa a diferença entre os relógios.

Mensagens: 1 byte de tipo, 4 de tamanho e o conteúdo.

| Tipo | Sentido | Conteúdo |
|---|---|---|
| `H` | celular → PC | o pedido: `play`, `cast` (tocar no PC) ou `uncast`, com o caminho e, no Bluetooth, a senha |
| `P` | os dois | ping de cada segundo, devolvido igual; 5 s de silêncio é queda |
| `S`, `B` | celular → PC | atraso estimado; despedida |
| `C`, `E` | PC → celular | aceito, com os dados do Bluetooth; recusa ou parada, com o motivo |
| `A`, `O` | PC → celular | som em PCM; som em Opus |

## Arquivos

| Parte | Onde |
|---|---|
| Servidor e saída virtual | `remote/link-speaker`, `remote/speaker_lib.py` |
| Som do celular no PC | `adb/link_adb/sound.py` |
| App | `android/.../ui/eltob/Speaker*.kt`, `OpusDecoder.kt` |
| Janela | `SpeakerPage` em `app/link_app/pages_hub.py` |
| Testes | `tests/test_speaker.py`, `DriftTest.kt` |

Precisa de `pw-record`, `pactl` e, no Bluetooth, da `libopus`.

## Limites

- Ligar o cabo com o som tocando não troca de caminho: pare e comece de novo.
- Com a tela apagada, o Android pode poupar o Wi-Fi e a folga aumentar.
- O PC só procura o Bluetooth do celular pelo nome.

## A confirmar em aparelho

- [ ] Som do PC no celular por Wi-Fi, USB e Bluetooth: ouvir, falhas e atraso real
- [ ] Tela apagada, queda e volta da rede, volume, retorno da saída de antes
- [ ] Som do celular no PC por Wi-Fi, USB e Bluetooth, e o celular mudo
- [ ] Trocar de sentido pelo app e pelo PC
