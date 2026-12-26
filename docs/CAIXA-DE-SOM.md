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

**Medido por Wi-Fi em 2026-12-26** (celular e PC em 5 GHz): fila de som no app de 13 a 43 ms, com a rede calma, mais 21 ms da saída do Android e 9 a 18 ms do PC (este, num teste local). USB e Bluetooth ainda não foram medidos; a ordem acima é o que se espera do desenho. Zero não existe: sempre há o buffer de áudio e a rede. Enquanto toca, o app mostra uma estimativa (ida e volta da rede, buffer e saída do Android), que não é uma medição do som no ar.

### Se o atraso estiver alto

O que decide é a oscilação do Wi-Fi, não a velocidade: cada pico vira folga no celular.

- **Os dois aparelhos em 5 GHz.** Em 2,4 GHz, 5% dos pings do celular ao roteador passavam de 58 ms; em 5 GHz, de 11 ms.
- **Busca de redes no PC.** Com sinal perto de -70 dBm, o PC procurava redes a cada 70 s, e por 5 s o ping passava de 100 ms. `iw event -t` mostra (`scan started`). Prender o perfil ao ponto de acesso acabou com ela: `nmcli connection modify REDE 802-11-wireless.bssid BSSID`, e reconectar. Só serve para rede com um ponto de acesso; ao trocar o roteador, limpar o campo.
- **Economia de energia do Wi-Fi no PC:** `802-11-wireless.powersave 2` no mesmo perfil desliga.
- Para ver a fila: `adb shell dumpsys media.audio_flinger`, linha do app, `FrmRdy` ÷ 48 = ms.

## Como funciona

```
saída virtual (saída nula do PipeWire + pw-record) ── remote/link-speaker ─┬─ TLS, porta 1761 (Wi-Fi, ou USB por adb reverse) ─ PCM ══ app (SpeakerService)
                                                  └─ Bluetooth RFCOMM ─ Opus ════════════════════════════════ app
som do celular ── scrcpy --no-video, ou Bluetooth A2DP ── saída de som do PC
```

- **Por rede e USB:** só o certificado de um aparelho pareado no KDE Connect passa. O som vai cru: 48 kHz, 16 bits, estéreo.
- **Por Bluetooth:** o PCM não cabe, então vai em Opus. Na conexão TLS o celular recebe uma senha, presa ao certificado dele, e a mostra ao chegar por Bluetooth. Desparear no KDE Connect fecha também esta porta. As senhas ficam em `~/.config/eltob-link/speaker.json`, só para o dono.
- **Atraso que não se acumula:** o PC descarta o som que a rede não levou a tempo. O app guarda o mínimo que não falha (`Drift`): a folga é o maior atraso de chegada dos últimos 30 s, então sobe com um pico da rede e volta em segundos depois que ele sai da conta. A diferença entre os relógios é compensada.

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
- Ao apagar a tela, o Android procura redes (`start pno scan` em `dumpsys wifiscanner`): o som falha por um instante e a fila passa de 100 ms, depois baixa. O app não tem como impedir. Se isso se repete com a tela apagada por muito tempo, ainda não foi medido.
- O PC só procura o Bluetooth do celular pelo nome.

## A confirmar em aparelho

- [ ] Som do PC no celular por Wi-Fi, USB e Bluetooth: ouvir, falhas e atraso real
- [ ] Tela apagada, queda e volta da rede, volume, retorno da saída de antes
- [ ] Som do celular no PC por Wi-Fi, USB e Bluetooth, e o celular mudo
- [ ] Trocar de sentido pelo app e pelo PC
