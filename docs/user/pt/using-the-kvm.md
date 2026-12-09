---
title: Usando o KVM
description: Abra a página do KVM, veja a tela do outro computador, use o teclado e o mouse dele, cole texto, envie combinações de teclas e conecte um pen drive ou CD virtual.
---

# Usando o KVM

## Ligue no computador

O aparelho precisa de dois cabos ligados ao computador que você quer controlar:

- **HDMI**: da saída de vídeo do computador para a entrada HDMI do aparelho. É a imagem.
- **USB**: da porta USB do aparelho para uma porta USB do computador. É o teclado, o mouse e os drives
  virtuais. Use o cabo que veio com o aparelho: alguns cabos levam só energia.

Um monitor local pode continuar no computador: ligue-o na saída HDMI do aparelho e ele mostra a mesma
imagem (em [Configurações](settings.md) há uma opção de privacidade para isso). Se esse monitor mostra
HDR, o computador pode ligar o HDR para ele. Na página do KVM, ligue **HDR input** no menu **System**
enquanto ele estiver ligado: um navegador numa tela HDR mostra a imagem em HDR, e qualquer outro a converte
para cores normais (**Don't convert** desliga isso). A página do KVM é do PiKVM e fica em inglês.

## Abra o KVM

Entre na página do aparelho e escolha **KVM**. A tela do outro computador aparece no seu navegador.
Clique nela e o seu teclado e mouse passam a controlar aquele computador.

- A imagem chega a 4K, a 30 quadros por segundo.
- O olho na tela frontal do aparelho conta quem está assistindo.
- Se a imagem estiver preta, o computador pode estar dormindo: na tela frontal, abra **Entrada HDMI** e
  toque em **Acordar**, ou aperte uma tecla no navegador.

## Som

O som do computador vem junto com a imagem. Na página do KVM, abra as configurações de vídeo e escolha
o modo **WebRTC H.264**, depois ligue **Multimedia** e aumente **Audio volume**. O computador precisa
mandar o som para a saída HDMI: num Mac, o aparelho aparece como saída nos ajustes de Som.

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
