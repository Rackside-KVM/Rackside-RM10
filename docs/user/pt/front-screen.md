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
- **Embaixo**: o endereço do aparelho (digite no navegador), a entrada HDMI (a resolução que o computador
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
| **Entrada HDMI** | O sinal, a resolução (com uma etiqueta **HDR** enquanto o computador manda HDR), quem está assistindo e a **Prévia**: a tela do computador, ao vivo, no aparelho. Sem sinal, o **Acordar** mexe o mouse e aperta Shift para acordar o computador. |
| **Acesso** | Liga ou desliga o SSH, o console serial e a mídia virtual (os drives no cabo USB), para quem administra o próprio aparelho. Pede um PIN; o SSH também precisa de uma chave adicionada na página web. Ligar ou desligar a mídia virtual ou o console serial reconecta o USB: o teclado e o mouse caem por alguns segundos, e um drive conectado é desconectado. |
| **Tela** | Luz, quando apaga, idioma, fuso horário e **Bloquear com PIN**. |
| **Aparelho** | A versão, o número de série e o endereço web. Toque em **Sistema** (a versão) para a **Atualização**, e em **Créditos** para as partes de código aberto. |
| **Bloquear** | Bloqueia a tela agora (ou cria um PIN). |

## Bloquear com PIN

Um PIN de 4 dígitos impede que quem passa pelo rack use a tela. Com PIN, a tela pede o código quando
acorda e quando o aparelho inicia. A prévia ao vivo também fica atrás do PIN, porque mostra a tela do
outro computador.

- Crie em **Tela**, **Bloquear com PIN** (digitado duas vezes), ou pelo bloco **Bloquear**.
- Depois de cinco PINs errados, a tela faz você esperar, e cada novo erro aumenta a espera. A contagem
  sobrevive a um reinício: desligar a energia não devolve as tentativas.
- Esqueceu? Entre na web e use **Remove PIN** na página **Privacy and ports**. Remover o PIN, ou criar
  um novo, zera a contagem de PINs errados.

## O botão de reset

O furinho no aparelho também é um botão.

- **Segurado por 10 segundos com o aparelho ligado**: restauração de fábrica. A tela faz a contagem
  regressiva; soltar antes do fim cancela. Veja [Recuperação](recovery.md).
- **Segurado enquanto você liga o aparelho na tomada**: modo de recuperação, usado para [instalar](install.md)
  ou para voltar ao firmware original. A tela guia você.
