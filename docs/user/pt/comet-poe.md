---
title: Comet PoE (RM1PE)
description: Instale o Rackside OS num GL.iNet Comet PoE pela página de recuperação, crie a senha com o botão de reset e use um adaptador Wi-Fi USB.
---

# Comet PoE (RM1PE)

O Rackside OS também é compilado para o GL.iNet Comet PoE (GL-RM1PE). Ele não tem tela frontal, então duas coisas
são diferentes do Comet Pro: você instala pela página de recuperação do U-Boot, e prova que está diante do aparelho
com o botão de reset, não com um código.

> **Use só uma imagem do RM1PE.** Nunca coloque uma imagem do Comet Pro (RM10) num Comet PoE, nem o contrário. O
> kernel errado pode danificar o chip da entrada HDMI, e gravar o firmware de novo pode não consertar.

## O que funciona

Testado em um Comet PoE: a inicialização, a página de configuração com o botão de reset, vídeo 1080p60, teclado e
mouse, H.264 e H.265 nos modos **Direct** e **WebRTC**, som por WebRTC, o cabo de rede e um adaptador Wi-Fi USB em 2,4 GHz.

Se a imagem atrasar, escolha **Direct** como modo de vídeo.

H.264 e H.265 são cobertos por patentes. Este projeto entrega o código-fonte, e nenhuma licença de patente.

## Faça a imagem

Não há um arquivo pronto para baixar. Você precisa da compilação para o RM1PE deste repositório e do firmware
RM1PE da própria GL.iNet, sobre o qual a imagem é montada. Isto foi testado com o
[1.10.3 da GL.iNet](https://fw.gl-inet.com/kvm/rm1pe/release/glkvm-RM1PE-1.10.3-1122-1795345153.img), SHA-256
`9e462a3d6356a367f906000e79698e0d75baf0c3641e4ff8b4d3173f1e4f0980`. Guarde esse arquivo: ele também é o caminho de
volta.

1. Compile: `BOARD=rm1pe scripts/build-os.sh`. O resultado fica em `/b/out-rm1pe/images`, no volume da compilação.
2. Copie `boot.img` e `rootfs.squashfs` de lá e monte a imagem (use `boot.img`, não `boot-dev.img`):

   ```sh
   python3 scripts/rkfw.py pack --base glkvm-RM1PE-1.10.3-1122-1795345153.img \
       --replace boot=boot.img --replace rootfs=rootfs.squashfs \
       --drop uboot --drop recovery --drop misc --drop oem --drop userdata \
       --out rackside-os-rm1pe-install.img
   ```

As opções `--drop` deixam o U-Boot e a recuperação do aparelho como estão, então a página de recuperação continua
funcionando depois.

## Instale pela página de recuperação

A página normal de atualização da GL.iNet recusa esta imagem ("Invalid firmware"), porque a GL.iNet não a assinou.
Use a página de recuperação:

1. Tire o aparelho da tomada. Ligue a porta Ethernet dele direto num computador e tenha à mão uma fonte USB-C: o
   computador não alimenta o aparelho pelo cabo.
2. Dê à porta Ethernet do computador o endereço `192.168.1.2`, máscara `255.255.255.0`, gateway `192.168.1.1`.
   Desligue qualquer VPN ou proxy.
3. Segure o botão de reset enquanto liga a energia. Solte depois que a luz piscar em azul 5 vezes. Ela então fica
   acesa.
4. Abra `http://192.168.1.1`. Escolha a imagem e clique em **Update firmware**. Não use as opções que atualizam o
   próprio U-Boot.
5. Deixe a energia ligada por pelo menos 5 minutos.
6. Volte a Ethernet do computador para automático e ligue o aparelho no seu roteador ou switch. Ele pega um endereço
   sozinho: procure `rackside` na lista de aparelhos do roteador.

Um computador que ficou em `192.168.1.2` pode perder a conexão quando você o ligar de volta na sua rede, então faça
o passo 6 antes disso.

Para instalar uma imagem mais nova depois, use **Install from a file** na página **System**: a página mostra um
número, e você aperta o botão de reset esse número de vezes, em duas rodadas. Ou repita os passos acima.

## Crie a senha com o botão de reset

A página de configuração pede o código da tela frontal. Este aparelho não tem uma, então use o botão:

1. Abra `https://<endereço>`. O navegador avisa sobre o certificado, que o próprio aparelho criou: continue.
2. Aperte o botão de reset **3 vezes rápido** (cada aperto com menos de um segundo).
3. Espere uns 10 segundos. A caixa do código vira um botão **Ask for a number**. Se não virar, recarregue a página.
4. Clique em **Ask for a number** e aperte o botão de reset tantas vezes quanto a página mostrar, cerca de uma vez
   por segundo.
5. A página pode mostrar um segundo número. Faça o mesmo de novo.
6. Defina a senha. O usuário é `admin`.

Você tem 10 minutos a partir dos 3 apertos. Se o tempo acabar, recomece do passo 2.

> **Não segure o botão por 10 segundos.** Isso é uma restauração de fábrica.

Os mesmos 3 apertos também funcionam depois, se você perder a senha: eles apagam a senha da web, e a página pede
uma nova ([Recuperação](recovery.md)).

## Wi-Fi USB

Ligue um adaptador compatível no aparelho, abra **Network** na página web e escolha a sua rede. Deixe o cabo ligado
até o Wi-Fi funcionar.

A imagem tem um driver de Wi-Fi, o `rtw88`, para adaptadores USB com o chip Realtek **RTL8812BU** ou **RTL8822BU**.
Só o ASUS `0b05:184c` foi testado. O driver também reconhece estes, não testados aqui:

| Marca | Adaptadores (ID USB) |
|---|---|
| ASUS | USB-AC55 B1 (`0b05:1841`), USB-AC58 A1 (`0b05:19aa`), `0b05:1870`, `0b05:1874` |
| Buffalo | WI-U2-866DM (`0411:03d1`), WI-U3-866DHP (`0411:03d0`) |
| D-Link | DWA-181 (`2001:331e`), DWA-182 D1 (`2001:331c`), DWA-183 D (`2001:331f`), DWA-T185 A1 (`2001:3322`) |
| Edimax | EW-7822ULC (`7392:b822`), EW-7822UTC (`7392:c822`), EW-7822UAD (`7392:f822`), `7392:d822`, `7392:e822` |
| ELECOM | WDB-867DU3S (`056e:4011`) |
| Hawking | HW12ACU (`0e66:0025`) |
| Linksys | WUSB6400M (`13b1:0043`), WUSB3600 v2 (`13b1:0045`) |
| LiteOn | `04ca:8602` |
| Mercusys | MA30H (`2c4e:0107`), MA30N (`2c4e:010a`) |
| Netgear | A6150 (`0846:9055`) |
| Realtek | `0bda:b812`, `0bda:b81a`, `0bda:b82c`, `0bda:2102` |
| TP-Link | Archer T3U v1 (`2357:012d`), Archer T3U Plus v1 (`2357:0138`), Archer T4U v3 (`2357:0115`), `2357:0116`, `2357:0117`, `2357:012e` |
| TRENDnet | TEW-805UBH (`20f4:805a`), TEW-808UBM (`20f4:808a`) |

Os fabricantes trocam o chip entre versões do mesmo modelo, então confira o ID USB e não só o nome. Outros chips não
funcionam, mesmo que a imagem tenha arquivos de firmware para alguns deles: os drivers deles não são compilados.

## Ponha um aparelho com cabo na rede do Wi-Fi

Em **Network**, entre numa rede Wi-Fi e depois clique em **Turn on** em **Bridge Wi-Fi to the cable**. Ligue o outro
aparelho (um Raspberry Pi, por exemplo) na porta Ethernet. Alimente o Comet por USB-C: essa porta não vai mais para um
switch PoE. Não ligue nela uma rede que tenha o próprio roteador: ela é para um aparelho
([Configurações](settings.md#network) tem os detalhes).

### Quando a ponte desliga

A ponte fica desligada até você ligar, e a escolha fica salva.

| O que acontece | Ponte | Sua escolha salva |
|---|---|---|
| O adaptador Wi-Fi USB não está lá ao iniciar | Desligada | Desligada depois de uns 30 segundos |
| O Wi-Fi está desligado ou não conecta ao iniciar | Desligada | Desligada depois de 5 minutos |
| O Wi-Fi é desligado ou cai depois | Desligada depois de uns 20 segundos | Mantida: a ponte volta quando o Wi-Fi volta |
| O adaptador Wi-Fi USB é retirado depois | Desligada | Mantida: a ponte volta quando o adaptador volta e conecta |
| Você aperta o botão de reset 5 vezes rápido, ou usa o botão da página | Desligada | Desligada |

Depois que a escolha é desligada, a ponte fica desligada até você ligar de novo. Enquanto a página web espera apertos
do botão de reset, 5 apertos respondem à página e não desligam a ponte.

A ponte foi testada em um aparelho. As regras desta tabela foram testadas numa rede simulada, ainda não num aparelho.

## Adicione uma chave SSH

1. Em **Privacy and ports**, cole a sua chave pública em **SSH** e aperte **Add key**.
2. A página mostra um número. Aperte o botão de reset esse número de vezes, mais ou menos uma vez por segundo, e espere.
3. A página mostra um segundo número. Faça o mesmo de novo. A chave é adicionada.
4. Ligue o SSH e entre como `root`.

Você tem 5 minutos. Se apertar outro número de vezes, nenhuma chave é adicionada: espere meio minuto e peça de novo.
Só apertos curtos: segurar o botão por 10 segundos apaga as suas configurações. Mais em
[Privacidade](privacy.md#chaves-ssh).

## Console serial e mídia virtual

O Comet Pro muda estes dois na tela frontal. Aqui eles são interruptores em **Privacy and ports**: clique em um e
aperte o botão de reset o número de vezes que a página mostra, em duas rodadas. A mudança reinicia o serviço do KVM,
então talvez você precise entrar de novo. O console serial precisa antes de uma senha de root (ligue o SSH, entre e
rode `passwd`).

## O que ainda não funciona

- **Baixar atualizações pela página web.** As versões publicadas são para o Comet Pro, então a página System não as
  oferece aqui, e o aparelho se recusa a instalar uma imagem feita para outro aparelho. Uma imagem que você mesmo
  compilou instala por arquivo: a página mostra um número, e você aperta o botão de reset esse número de vezes, em
  duas rodadas.

## Volte ao firmware da GL.iNet

Siga "Instale pela página de recuperação" com o arquivo da própria GL.iNet. Isto não foi testado depois de instalar o
Rackside OS. A GL.iNet descreve os mesmos passos em
[How to unbrick KVM via U-Boot](https://docs.gl-inet.com/kvm/en/faq/how_to_unbrick_kvm_via_u-boot/). Pode apagar as
suas configurações.
