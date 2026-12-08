# Telinha

A tela de toque da frente do RM10 (180x456 em pé, usada deitada: 456x180) mostra o app
`rm10-screen` (`src/rm10-screen`), em C com LVGL 9.6. O desenho segue o canvas da telinha
(<https://claude.ai/artifact/2Fs9kL9dkcDt2DqF3tyRA3>), no design system do app do Rackside. O
`gl_kvm_gui` da GL.iNet não entra na imagem.

## O que já tem (2026-12-07)

| Tela | Mostra | De onde vem |
| :--- | :--- | :--- |
| Booting | etapas do boot: sistema, rede, vídeo, web | rota padrão com endereço, kvmd respondendo, porta 443 aberta |
| Main | marca, data, hora; rede (Wi-Fi com nome e sinal, cabo com velocidade, ou nenhuma), temperatura, tempo ativo; endereço, entrada HDMI, quem assiste | `os-release`, relógio, `/proc/net/route`, extensões sem fio, `/proc/net/wireless`, `/sys/class/net`, `/sys/class/thermal`, chip HDMI, kvmd |
| Panel | menu em 8 blocos, LED de rede e de HDMI | os mesmos dados |
| Device | sistema e build, número de série, tempo ligado, endereço da web | `os-release` (`NAME`, `VERSION_ID`, `BUILD_ID`), device tree, `/proc/uptime` |
| Error | falha de hardware, segurar 1 s para reiniciar | texto pronto; ainda não há quem dispare a tela |
| HDMI input | sinal, resolução e Hz, quem assiste, saída HDMI, botão Prévia; sem sinal, botão Acordar | chip HDMI (timings), kvmd, modo de privacidade em `/userdata/system/kvmd/privacy` |
| HdmiPreview | a imagem da entrada em 320x180, cerca de 2 por segundo; toda preta, o aviso de tela apagada com Acordar | streamer do kvmd (`/snapshot`) |
| Credits | os principais pacotes da imagem, com versão e licença, e o total; aponta para a página /legal | `/usr/share/rm10-screen/credits.tsv`, gerado na montagem |
| Display | luz, tempo para apagar (30 s, 1 min, 5 min, nunca), idioma, fuso horário e PIN | `/userdata/system/screen/settings`; o fuso pelo extras |
| TimeZone | região, depois cidade, com a diferença para UTC; a atual em destaque | `network/timezones` do extras (a `zone.tab` do sistema) |
| SetupCode | o código da primeira senha da web e quanto falta para vencer | `setup/code` no socket da telinha |
| Network | no desenho da Sem rede: online ou não, o nome para abrir no navegador (`<nome>.local`), por onde está conectado (rede e sinal), cabo e Wi-Fi com o endereço ou o motivo de não ter, e os botões Manual (lista de redes, em âmbar) e Pelo celular, como na Sem rede | `/state` do extras (endereço por interface), `/proc/net/wireless` |
| Lock | teclado de PIN: pede o PIN ao acordar; também cria um PIN novo, digitado duas vezes | `pin=` em `/userdata/system/screen/settings` |
| Serial | console serial no USB, ligado ou não, e a chave para mudar (só com PIN) | `/api/extras/privacy/serial` no socket da telinha |
| Offline | sem rede: cabo e Wi-Fi salvo, botões Manual e Pelo celular | `/state` do extras |
| Wi-Fi | redes ao alcance, sinal, salva ou aberta; a atual em destaque | `wifi/scan` e `/state` do extras |
| Keyboard | senha da rede, com mostrar e ocultar | digitado na tela; vai só no pedido de conexão |
| Joining, JoinFailed, SetupDone | entrando, não entrou (senha errada, rede sem resposta), conectado com o endereço da web | o trabalho de conexão do extras |
| Phone (passo 1 e 2) | o Wi-Fi próprio em QR, com nome e senha; com um celular nele, o QR da página | `phone/state` no socket da telinha |

**Entrada HDMI.** Lida direto do chip de captura (`VIDIOC_SUBDEV_QUERY_DV_TIMINGS` no subdispositivo
do LT6911C, achado pelo nome). O chip responde mesmo sem ninguém assistindo, quando o kvmd está com o
vídeo parado.

**Quem assiste.** Do estado do streamer no kvmd: clientes MJPEG, mais um quando a saída H.264
(WebRTC pelo Janus) tem algum cliente. O kvmd não conta os clientes WebRTC um a um, então dois
navegadores pelo WebRTC aparecem como um.

**Hora.** Do relógio do sistema, acertado pela rede, no fuso escolhido em Tela > Fuso horário ou na página
Network (UTC até alguém escolher). O app chama `tzset()` a cada segundo, então a troca de fuso aparece no
relógio sem reiniciar.

**Acordar.** Sem sinal na entrada HDMI, o botão Prévia vira Acordar, como no app: o kvmd mexe o mouse um
pouco e volta (`send_mouse_nudge`, patch `0005` do kvmd, em volta da última posição, como o jiggler) e
aperta Shift. A tela diz que mandou e espera a imagem por 3 s. Como no app, sem sinal só conta depois de
1,5 s sem ele (a entrada cai um instante ao trocar de resolução).

**Tela apagada.** Com sinal mas a imagem toda preta (o monitor do computador dormiu e a placa de vídeo
continua mandando preto), a prévia mostra "A tela está apagada" com Acordar por cima da imagem. A regra é
a do `BlankDetector` do app: uma amostra por segundo de uma grade do quadro, média abaixo de 20 e pico
abaixo de 40 em 3 amostras seguidas; a primeira imagem que não é preta tira o aviso. Só a prévia vê a
imagem: a tela de entrada não liga o vídeo para conferir.

**Primeira senha da web.** Enquanto a web não tem senha, a página `/setup/` pede um código, e a telinha
o mostra na frente (SetupCode), acendendo a luz e sem apagar enquanto ele vale. Com PIN, o código fica
atrás do teclado de PIN. Usado ou vencido, a tela volta para a home.

**Build.** O `scripts/sistema.sh` grava o commit do repositório no `BUILD_ID` do `os-release`
(com `+` quando havia mudança não commitada). O sistema ainda não tem número de versão
(`VERSION_ID`); a tela mostra só o build até ele existir.

**Home em três estados.** A interface da rota padrão diz como o aparelho está na rede: com
`/sys/class/net/<interface>/wireless` é Wi-Fi (nome da rede pelas extensões sem fio, que não pedem
privilégio, e sinal em dBm de `/proc/net/wireless`, em 1 a 4 barras); sem isso é cabo (velocidade de
`/sys/class/net/<interface>/speed`). Sem rota ou sem endereço, a home mostra a rede em vermelho e a
faixa de baixo convida a configurar. A etiqueta âmbar é a primeira palavra do `NAME` do `os-release`,
que vem do `config/marca.env`.

## Prévia ao vivo

O kvmd só liga o vídeo enquanto alguém assiste. Com a tela da prévia aberta, o app abre o websocket do
kvmd com `stream=1` (o mesmo pedido da página web) e pega o quadro do streamer pelo socket dele, duas
vezes por segundo. O JPEG de 4K (cerca de 770 kB) é lido já reduzido a 1/8 pelo libjpeg e encaixado em
320x180. Ao sair da tela, o websocket fecha e o kvmd desliga o vídeo se ninguém mais assiste.

A prévia conta como alguém assistindo: no modo de privacidade 3 (fechar a saída HDMI enquanto alguém
assiste), abrir a prévia fecha a saída. Sem sinal, o botão Prévia fica apagado. O PIN da tela Lock, quando
existir, deve valer antes da prévia, porque ela mostra a tela do computador a quem está na frente do rack.

O estado ao vivo segue o trilho da sessão do app: LED verde fixo e AO VIVO em âmbar, com a taxa real
embaixo.

## Créditos e avisos de terceiros

A montagem gera a lista sozinha, dos dados do próprio Buildroot (`make show-info`, que só lê a
configuração): `board/rm10/credits.py`, chamado no post-build, escreve a lista da telinha e a página web
`/legal` (atrás do login, como as outras). A página tem cada pacote de terceiros da imagem com versão,
licença, o texto de cada arquivo de licença que vem com o código, de onde o código vem e quantos patches
o aparelho aplica nele. Os pacotes do próprio repositório (versão `local`) ficam de fora.

A telinha mostra os principais, na ordem de `MAIN` no script, e o total. Aparelho > CRÉDITOS abre a
tela.

## PIN

Com PIN, a tela bloqueia ao apagar a luz e ao ligar o aparelho (o boot aparece; depois, o teclado de
PIN). Bloqueada, só mostram o teclado de PIN, o boot e a tela de erro: relógio, menu, prévia e
configurações ficam atrás dele. O bloco Bloquear do menu bloqueia na hora; sem PIN, cria um.

O PIN tem 4 dígitos, criado em Tela > Bloquear com PIN (digitado duas vezes) ou pelo bloco Bloquear.
Guarda-se só o hash (SHA-256 de um sal aleatório e do PIN) no arquivo de configuração, que passa a ser
0600. Cinco PINs errados seguidos fazem esperar 30 s. Desligar a chave tira o PIN: quem chega à tela
Tela já passou pelo bloqueio. No modo de criar, o cadeado vira uma seta de voltar (o quadro Lock só
desenha o desbloqueio).

**PIN perdido.** A página Privacy and ports da web (com login) mostra se há PIN e tem Remover PIN; a
telinha relê o arquivo em 3 s e, se estava no teclado de PIN, volta para a home. Sem a senha da web
também, o caminho é o reset de fábrica pelo botão.

## Reset de fábrica

Segurar o botão reset (o `gpio-keys` "keys", `KEY_RESTART`) por 10 s com o aparelho ligado apaga as
configurações e reinicia. A telinha mostra a contagem por cima de tudo, o teclado de PIN inclusive (o botão
é físico e apaga tudo), e soltar antes cancela. Quem apaga é o `reset-button.service` (root), que lê o
mesmo botão; a telinha só lê o estado do botão (`EVIOCGKEY`) para desenhar. O que sai e o que fica está em
[sistema.md](sistema.md).

## Console serial

A chave liga ou desliga o console serial de root no USB, pelo extras. Só funciona com PIN na tela:
sem PIN, a tela mostra o estado e diz para criar um em Tela. Também fica parada sem senha de root
(o console não liga sem ela) e quando a imagem de desenvolvimento força o console. Mudar reconecta o
USB, e com ele teclado e mouse do computador controlado.

## Sem rede

Se o boot passa 30 s sem endereço, a telinha sai do Booting para Sem rede, que oferece sempre os dois
caminhos: Manual (lista de Wi-Fi e teclado na própria tela) e Pelo celular. Ligar um cabo ou a rede salva
voltar leva direto para a home. Tocar na home sem rede também abre Sem rede.

**Pelo celular.** O botão (em Sem rede e no topo do Wi-Fi) liga o Wi-Fi próprio do aparelho: `ap0`, um
segundo modo no mesmo rádio do `wlan0`, com WPA2, nome do sistema mais os 4 últimos dígitos do MAC
(`RACKSIDE-3C5A`) e uma senha nova a cada vez, mostrada só na telinha. O passo 1 é o QR padrão de entrar
em Wi-Fi; quando um celular entra, o passo 2 mostra o QR da página (`10.42.0.1`). O DNS desse Wi-Fi
responde tudo com o próprio aparelho, então o celular abre a página sozinho, como um portal. A página
lista as redes e pede a senha; a conexão que ela começa aparece na telinha nas mesmas telas de Entrando,
Não entrou e Conectado. O Wi-Fi próprio fecha em 10 minutos, no X, ou 30 s depois de o aparelho entrar
numa rede (para a página mostrar o endereço novo). Precisa de um toque na telinha: ninguém liga de longe.
Com a tela nesse passo, ela não apaga.

A lista vem do extras pelo socket da telinha, numa thread à parte (a busca leva alguns segundos e a tela
não trava). Rede salva entra com a chave já guardada (`wifi/join`); aberta entra direto; com senha abre
o teclado. O teclado aceita o que o WPA aceita (8 a 63 caracteres ASCII) e só libera Entrar com a senha
válida; a senha fica na memória só até o pedido sair. Enquanto a conexão roda (até 30 s), a tela não
volta sozinha para a home. Se não entra, o extras volta para a rede de antes e a tela diz por quê.

## Idiomas

Inglês e português do Brasil. Os textos das telas ficam numa tabela só (`src/i18n.c`), uma coluna por
idioma; um teste confere que nenhum texto falta nas duas. Datas e dias da semana seguem o idioma
(`SEG 07 DEZ`); números, unidades, nomes de rede e endereços não se traduzem.

O idioma fica em `/userdata/system/screen/settings` (`lang=en` ou `lang=pt`), que sobrevive às
atualizações. O app relê o arquivo a cada 3 s e, se o idioma mudou, monta as telas de novo na mesma
tela em que estava. Na telinha, a escolha fica em Menu > Tela.

O simulador desenha cada tela nos dois idiomas (`Main-en.bmp`, `Main-pt.bmp`, e a home também no cabo
e sem rede), para conferir que o português cabe.

## Tela, toque e luz

- O app desenha numa área de 456x180 e gira um quarto para a esquerda ao copiar para o framebuffer
  (é o sentido das telas do U-Boot da GL.iNet, com o texto subindo).
- O toque vem do driver `0008` do kernel ([kernel.md](kernel.md)), pelo nome do dispositivo
  (`SPD2010 touchscreen`). O app procura de novo a cada 2 s se ele ainda não apareceu ou sumiu.
- Sem toque por 30 s, volta para o relógio; depois do tempo escolhido em Tela (1 min de saída), apaga a
  luz de fundo. A luz vai de 5 a 100% (80% de saída) e muda enquanto o dedo arrasta; o arquivo
  (`brightness=`, `sleep=` em segundos, 0 para nunca) é gravado quando o dedo solta. Valor fora do que a
  tela oferece volta ao de saída. O primeiro toque com a luz
  apagada só acende, não aperta nada.
- A tela apaga só pela luz de fundo. Desligar o painel (`blank`) reseta o toque, que é o mesmo chip, e
  ele não acordaria com um toque. A regra antiga do udev que apagava a telinha no boot saiu.

## Permissões

Usuário próprio, `rm10-screen`, nos grupos `video` (framebuffer e luz de fundo, por uma regra de udev),
`input` (toque), `kvmd` (chip HDMI) e `kvmd-selfauth` (o kvmd aceita pelo socket unix sem senha os
membros desse grupo). O `sudo` libera só `systemctl reboot`, para a tela de erro.

Para configurar o Wi-Fi, a telinha fala com o extras por um socket só dela,
`/run/rm10-extras/screen.sock` (grupo `rm10-screen`), que serve apenas as rotas de rede (com o fuso), a
chave do console serial (`/api/extras/privacy/serial`, que a telinha só usa atrás do PIN) e o código da
primeira senha (`/api/extras/setup/code`, que o socket da web não serve). O botão Acordar fala direto
com o kvmd, pelo mesmo socket da prévia. O socket da web
(`extras.sock`, grupo do nginx) continua com a API inteira, atrás do login; a telinha não alcança HDMI,
USB, EDID nem senha de root.

## Conferir contra o canvas

`make sim` gera `build/screen-sim`, que desenha cada tela com dados de exemplo em BMP:

```
make sim LVGL_DIR=<fonte do lvgl 9.6.0>
. ../../config/marca.env
SIM_NAME="$MARCA_NOME" SIM_HOST="$MARCA_HOST" build/screen-sim <pasta com space-grotesk/, jetbrains-mono/ e inter/> <pasta de saída>
```

`make test` roda os testes das funções puras (giro do toque e da imagem, formatos de texto). O
Buildroot roda os testes antes de compilar o app.

## Fontes

Space Grotesk (bold), JetBrains Mono (medium e semibold) e Inter (regular, medium e semibold), todas
SIL OFL, cada uma num pacote do Buildroot com download e hash fixos. O LVGL desenha direto dos TTF
(Tiny TTF). O relógio do canvas usa Space Grotesk 600; o pacote estático só tem 500 e 700, e o app usa
700.
