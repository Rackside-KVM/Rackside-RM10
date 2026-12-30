---
title: A tela frontal
description: O que a tela de toque na frente do aparelho mostra, o menu, os ajustes da tela, o bloqueio com PIN, a prévia ao vivo e o Acordar.
---

# A tela frontal

A telinha de toque na frente mostra como o aparelho está e deixa você configurá-lo sem computador. Ela
fala português e inglês.

## Início

![A tela inicial](../images/main-pt.png)

- **A hora e a data**, no fuso horário que você escolheu.
- **A rede**: o nome do Wi‑Fi e o sinal, ou o cabo. Vermelho quer dizer sem rede; toque para configurar.
- **Temperatura e tempo desde o último início.**
- **Embaixo**: o endereço do aparelho (digite no navegador), a entrada HDMI (a resolução, a taxa de atualização e HDR ou SDR, que o computador
  envia, ou sem sinal) e o olho com quantas pessoas estão assistindo.

A tela volta ao início depois de 30 segundos sem toque e apaga a luz depois do tempo que você escolher (1
minuto no começo). Um toque acorda a tela; esse primeiro toque não aperta nada.

## O menu

Toque no relógio para abrir o menu. Toda tela tem uma faixa **Voltar** na borda esquerda.

![O menu](../images/panel-pt.png)

| Bloco | O que faz |
| :--- | :--- |
| **Relógio** | Volta ao início. |
| **Rede** | Como o aparelho está conectado, o nome e o endereço dele, e botões para configurar o Wi‑Fi. |
| **Wi‑Fi** | As redes por perto. Toque em uma para entrar; se tiver senha, abre um teclado. **Pelo celular** faz isso a partir do seu celular. |
| **Entrada HDMI** | O sinal, a resolução, a taxa de atualização e uma etiqueta **HDR** ou **SDR** com o que o computador manda, quem está assistindo e a **Prévia**: a tela do computador, ao vivo, no aparelho. Sem sinal, o **Acordar** mexe o mouse e aperta Shift para acordar o computador. |
| **Acesso** | Liga ou desliga o SSH, o console serial e a mídia virtual (os drives no cabo USB), para quem administra o próprio aparelho. Pede um PIN; o SSH também precisa de uma chave adicionada na página web. Ligar ou desligar a mídia virtual ou o console serial reconecta o USB: o teclado e o mouse caem por alguns segundos, e um drive conectado é desconectado. |
| **Tela** | Luz, quando apaga, idioma, fuso horário e **Bloquear com PIN**. |
| **Aparelho** | A versão, o número de série e o endereço web. Toque em **Sistema** (a versão) para a **Atualização**, e em **Créditos** para as partes de código aberto. Toque na linha **WEB** para o **Acesso web**, onde segurar **SEGURE PARA APAGAR** por 2 segundos apaga a senha da web e a chave de dois fatores ([Recuperação](recovery.md)). |
| **Bloquear** | Bloqueia a tela agora (ou cria um PIN). |

## Bloquear com PIN

Um PIN de 4 dígitos impede que quem passa pelo rack use a tela. Com PIN, a tela pede o código quando
acorda e quando o aparelho inicia. A prévia ao vivo também fica atrás do PIN, porque mostra a tela do
outro computador.

- Crie em **Tela**, **Bloquear com PIN** (digitado duas vezes), ou pelo bloco **Bloquear**.
- Depois de cinco PINs errados, a tela faz você esperar, e cada novo erro aumenta a espera. A contagem
  sobrevive a um reinício: desligar a energia não devolve as tentativas.
- Esqueceu? Toque em **Esqueceu o PIN?** no teclado. Ele diz o que fazer: entre na web e use **Remove PIN**
  na página **Privacy and ports** ou, se você também não tem a senha da web, aperte o botão reset 3 vezes,
  rápido. Remover o PIN, ou criar um novo, zera a contagem de PINs errados.

## Um pedido da web

Algumas mudanças feitas na página web dão controle total do aparelho a quem as faz: adicionar uma chave SSH
ou instalar uma imagem que não foi verificada. Para elas, a página pede um código que só a tela frontal
mostra, então é preciso haver alguém junto ao aparelho.

Quando um pedido chega, a tela acende e mostra **PEDIDO DA WEB**: o que está sendo aprovado (a impressão
digital da chave e o comentário dela, ou a soma de verificação e o tamanho da imagem), um código de 6 dígitos
e o tempo que resta (5 minutos).

- Se foi você que pediu: digite o código na página web, e só nela. Compare a impressão digital ou a soma de
  verificação com a que a página mostra.
- **Depois** esconde o código na tela sem recusar: o pedido mantém o prazo. A tela vem para a frente uma vez
  para cada pedido, e fica acesa só nos 2 primeiros minutos. Depois de Depois ou de Recusar, novos pedidos
  não vêm para a frente nem acendem a tela por 10 minutos (20, 40 e no máximo 1 hora se você continuar
  dispensando), e nunca mais de 4 vezes e 5 minutos acesa por hora. Enquanto um pedido espera e não está na
  frente, uma etiqueta âmbar **PEDIDO DA WEB** aparece ao lado do nome na tela inicial: toque nela para ver o
  código. Um código usado, ou um toque na etiqueta, encerra a pausa.
- Se não foi você: toque em **Recusar**. Ninguém precisa ver o código, e você nunca deve dizê-lo a ninguém,
  não importa como peçam. Um pedido sem resposta termina sozinho em 5 minutos.
- Com PIN, o código não aparece com a tela bloqueada: o teclado avisa que há um pedido da web. Digite o PIN
  e o código aparece.
- Quem está digitando um PIN ou uma senha de Wi-Fi não é interrompido: o código aparece quando você sai
  dessa tela.

## Recuperação pelo botão

Se você não tem como entrar, apertar o botão reset 3 vezes, rápido, apaga o acesso web e abre uma janela
de 10 minutos. A tela mostra **RECUPERAÇÃO** com o tempo que falta e o que fazer, até sobre o teclado do
PIN: abra o endereço em um navegador da sua rede, que mostra dois números, e aperte o botão essas vezes, um
depois do outro, cerca de uma por segundo. A tela nunca mostra os números: eles estão no seu navegador.

- **PEDIDOS** conta os navegadores que pediram, e **APERTOS** os apertos contados até agora.
- **Dois navegadores pediram**: não aperte. Os dois foram recusados. Feche outras abas ou use uma rede só
  sua, e peça de novo.
- **A contagem não bateu**: aquele navegador foi recusado. Peça de novo nele para ter números novos.
- **Confirmado**: crie a senha nova naquele navegador.
- Toque na tela para escondê-la. Ela volta sozinha no próximo passo. Quando a janela termina, ou a senha é
  criada, a tela volta ao relógio ou ao teclado.

Veja [Recuperação](recovery.md).

## O botão de reset

O furinho no aparelho também é um botão.

- **Segurado por 10 segundos com o aparelho ligado**: restauração de fábrica. A tela faz a contagem
  regressiva; soltar antes do fim cancela. Veja [Recuperação](recovery.md).
- **Apertado 5 vezes rápido**: desliga a **Bridge Wi-Fi to the cable**. Não enquanto uma página espera apertos: aí
  eles respondem à página.
- **Segurado enquanto você liga o aparelho na tomada**: modo de recuperação, usado para [instalar](install.md)
  ou para voltar ao firmware original. A tela guia você. Se o aparelho ligar normalmente, a tela fica como
  sempre e nada é apagado: segurar desde que liga não é restauração de fábrica. Tire da tomada e tente de novo.
  Soltar e apertar de novo com o aparelho ligado é um novo aperto, que apaga depois de 10 segundos.
