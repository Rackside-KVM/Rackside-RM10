---
title: Usando o KVM
description: Abra a página do KVM, veja a tela do outro computador e ouça o som dele, mostre HDR, use o teclado e o mouse dele, cole texto, envie combinações de teclas e conecte um pen drive ou CD virtual.
---

# Usando o KVM

## Ligue no computador

O aparelho precisa de dois cabos ligados ao computador que você quer controlar:

- **HDMI**: da saída de vídeo do computador para a entrada HDMI do aparelho. É a imagem.
- **USB**: da porta USB do aparelho para uma porta USB do computador. É o teclado, o mouse e os drives
  virtuais. Use o cabo que veio com o aparelho: alguns cabos levam só energia.

Um monitor local pode continuar no computador: ligue-o na saída HDMI do aparelho e ele mostra a mesma
imagem (em [Configurações](settings.md) há uma opção de privacidade para isso). O computador então vê
esse monitor: o nome, o perfil de cor e, se ele mostra HDR, o HDR (veja [HDR](#hdr)).

## Abra o KVM

Entre na página do aparelho e escolha **KVM**. A tela do outro computador aparece no seu navegador.
Clique nela e o seu teclado e mouse passam a controlar aquele computador.

- O outro computador escolhe a resolução e a taxa de atualização, como em qualquer monitor: até 4K a 60 Hz ou
  1080p a 120 Hz, se o monitor da saída HDMI aceitar. Sem monitor nela, até 4K a 30 Hz ou 1080p a 120 Hz.
- Para jogos, escolha 60 Hz: o monitor recebe o 4K inteiro, e o navegador recebe 1080p a 60 quadros por segundo.
  Para texto no navegador ou para HDR, escolha 4K a 30 Hz, que chega ao navegador em 4K. Para HDR a 60 Hz, escolha
  2560x1440, se o monitor tiver (um Mac não mostra essa opção quando o monitor é 4K).
- O monitor fica escuro por alguns segundos a cada troca de modo. Se continuar escuro, escolha outro modo pela página do KVM.
- Enquanto pouca coisa se mexe na tela (ler, digitar, mover o mouse), o navegador mostra exatamente o que o aparelho captura, sem
  borrão de compressão. Quando muita coisa se mexe, como num vídeo, a imagem é comprimida, e volta a ficar exata logo depois que para.
  Isso vale para H.264 (Direct e WebRTC), com bitrate de 3 Mbps ou mais em 1080p e 10 em 4K; o MJPEG é sempre comprimido.
- Numa rede lenta, baixe o **FPS limit** ou a taxa nas configurações de vídeo. Uma tela parada usa pouco da sua rede, e uma em
  movimento usa o que precisar, até a taxa definida nas configurações de vídeo.
- O olho na tela frontal do aparelho conta quem está assistindo.
- Se a imagem estiver preta, o computador pode estar dormindo: na tela frontal, abra **Entrada HDMI** e
  toque em **Acordar**, ou aperte uma tecla no navegador.

## Resposta do mouse e tempo de vídeo

Em **System** → **Keyboard & mouse settings**, **Mouse polling** ajusta o intervalo entre os envios
enquanto você move o mouse. O primeiro movimento é enviado na hora. O padrão é 10 ms. Experimente 4 ms
para uma resposta mais rápida. Se a conexão ficar sobrecarregada, aumente o intervalo. Você pode
escolher de 1 a 100 ms. A frequência real depende também do mouse e do navegador.

Com **Direct H.264**, abra **System** → **Video settings**. A cada segundo você vê quantos quadros
chegaram, quantos o navegador desenhou e quantos ele substituiu por quadros mais novos antes de desenhar.
Uma tela de 60 Hz, por exemplo, só exibe metade dos quadros de uma transmissão a 120 fps. **To canvas**
mede o tempo entre o navegador receber o quadro e desenhá-lo. A mediana é o valor do meio. Em 95% dos
casos, esse tempo foi de no máximo o valor indicado por **p95**. A medida exclui a captura HDMI, o
trajeto pela rede até o navegador e o tempo que a tela leva para mostrar a imagem.

## Som

O som do computador vem junto com a imagem. Na página do KVM, abra as configurações de vídeo e escolha
o modo **WebRTC H.264**, depois ligue **Multimedia** e aumente **Audio volume**. O computador precisa
mandar o som para a saída HDMI: num Mac, o aparelho aparece como saída nos ajustes de Som.

## HDR

Com um monitor que mostra HDR na saída HDMI do aparelho, o computador pode mandar HDR, e o monitor mostra
como sempre. O aparelho passa o sinal; quem decide é o computador.

1. **No computador**, ligue o HDR na tela do aparelho, que tem o nome do monitor: no Mac, **Alto Alcance
   Dinâmico** em Ajustes do Sistema, Telas; no Windows, **Usar HDR** nas configurações de vídeo.
2. **Na página do KVM**, abra o menu **System**. **HDR input** tem três posições. **Auto**, o padrão,
   segue o que o computador diz que manda (as cores no sinal de vídeo dele: BT.2020 é HDR), então ligar ou
   desligar o HDR no computador não pede nada aqui, e a linha ao lado da chave diz o que o computador manda
   agora. **On** e **Off** forçam, para um computador que diz errado ou não diz nada. A escolha fica salva
   em cada navegador.
3. Um navegador que mostra HDR numa tela HDR (Chrome ou Edge) mostra a imagem em HDR. Qualquer outro,
   inclusive o Safari, converte para cores normais na hora. **Don't convert** desliga isso e mostra a
   imagem como chega, desbotada.

Com **Auto**, quando o computador não diz nada (sem sinal, ou o segundo e pouco em que a imagem trava de
novo depois de uma mudança), a página mantém o que mostrava. Se um computador manda HDR mas não avisa, ou a
imagem fica escura e forte demais, use **On** ou **Off**.

A tela frontal mostra **HDR** ou **SDR**, o que o computador manda, na tela inicial e ao lado da resolução em
**Entrada HDMI**.

- Ligar ou desligar o HDR no computador faz a imagem sumir por um ou dois segundos. Se a página do KVM
  ficar sem imagem, depois de alguns segundos o aparelho faz o computador mandar de novo, e a tela do
  computador apaga uma vez por um instante.
- Sem monitor na saída HDMI, ou com um que não mostra HDR, o computador não oferece HDR para o aparelho.
- O aparelho recebe no máximo 4K a 30 Hz com 8 bits por cor em cor cheia (RGB ou YCbCr 4:4:4), ou 4K a 60 Hz com cor reduzida (YCbCr 4:2:0), sem HDR. O Mac
  manda HDR em meia cor (YCbCr 4:2:2), que leva 10 bits e cabe. Um computador que só oferece HDR com
  10 bits em cor cheia pode não oferecer HDR para o aparelho. Testado com um Mac a 4K30.
- A página do KVM e o menu são do PiKVM, em inglês.

## Teclas que o seu computador guarda para si

Algumas combinações de teclas nunca chegam ao outro computador, porque o seu próprio computador as
captura antes (Ctrl+Alt+Delete no Windows, Command+Tab no Mac). Use o menu **Shortcuts** (atalhos) na
barra de cima do KVM para enviá-las.

Para digitar um texto longo (uma senha ou um comando), use o menu **Text** (texto): cole o texto lá e o
aparelho digita no outro computador, tecla por tecla.

## Drives virtuais

O aparelho pode funcionar como um pen drive USB ou um CD para o outro computador. Use para instalar um
sistema operacional ou rodar um disco de resgate sem ir até a máquina.

1. Abra o menu **Drive** (unidade) na barra de cima do KVM.
2. **Upload new image** (enviar imagem nova): escolha um arquivo de imagem do seu computador (`.iso` ou
   `.img`). Ele fica guardado no aparelho, que tem cerca de 27 GB para imagens.
3. Escolha o arquivo em **Image** (imagem), ponha **Mode** (modo) em **CD/DVD** ou **Flash** e clique em
   **Connect drive** (conectar unidade).
4. O outro computador vê um drive novo. Para iniciar por ele, escolha-o no menu de boot do computador.

Trocar entre CD e pen drive reconecta o USB por alguns segundos, então o teclado e o mouse somem e
voltam.

> **No Mac**, a tela bloqueada recusa drives novos. Desbloqueie o Mac primeiro. Ejete o drive no Mac
> antes de desconectá-lo no aparelho.

## Mais

A página do KVM é do [PiKVM](https://docs.pikvm.org/), o projeto de código aberto em que o Rackside OS se
baseia. A documentação dele explica cada menu em detalhe. Alguns recursos do PiKVM precisam de hardware
que este aparelho não tem (botões de energia por ATX, por exemplo), por isso não aparecem.
