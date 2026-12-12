---
title: Configurações
description: As páginas web do próprio aparelho, Network, Privacy and ports, Identity e System, e o que cada ajuste faz.
---

# Configurações

Entre na página do aparelho. Ao lado de **KVM**, a página inicial tem as páginas do próprio aparelho.

## Network

- **Wi‑Fi**: procure redes, entre em uma (ou em uma oculta, pelo nome) e veja as salvas. Se uma rede nova
  não conectar em 30 segundos ou a senha estiver errada, o aparelho volta para a rede que tinha.
- **Cable**: automático (o mais comum), ou um endereço fixo com gateway e servidores DNS. Um endereço fixo
  que derrube o acesso à página se desfaz sozinho em 2 minutos, para que um erro de digitação não deixe
  você trancado do lado de fora. Reiniciar antes de a página confirmar também desfaz a mudança.
- **Device name**: o nome dele na sua rede. Com `rackside`, a página fica em
  `https://rackside.local`.
- **Time zone**: um toque pega o fuso do seu navegador.

## Privacy and ports

- **HDMI output**: o que um monitor ligado na saída HDMI do aparelho mostra.
  **Always on**, **Off while someone is watching** (fica escura enquanto alguém usa o KVM, para
  que quem está perto do rack não veja o seu trabalho) ou **Always off**.
- **Front screen PIN**: mostra se a tela tem PIN e tem o **Remove PIN**, para quando
  alguém esqueceu.
- **SSH**: para administradores. Uma linha de comando no aparelho pela rede. Vem desligado e só aceita as
  chaves listadas ali, nunca senha: cole a sua chave pública (a linha de `~/.ssh/id_ed25519.pub`),
  **Add key**, e depois ligue. Remover a última chave desliga o SSH.
- **Serial console over USB**: para administradores. Acrescenta uma porta serial no mesmo cabo USB, para
  alcançar o aparelho quando a rede falha. Vem desligado e precisa de uma senha de root: ligue o SSH,
  entre e rode `passwd`.

## Identity

O que o outro computador enxerga do aparelho: um teclado, um mouse e um drive USB, e um monitor na porta
HDMI dele. A maioria das pessoas nunca muda isso. Alguns computadores e programas tratam de outro jeito
um aparelho chamado "PiKVM"; aqui você pode dar outros nomes. Com um monitor na saída HDMI do aparelho
e nenhum nome definido aqui, o computador vê o nome e as cores desse monitor e usa o perfil de cor dele.
**Apply** reconecta o teclado e o mouse, ou
deixa a tela do computador escura por um instante. **Back to the defaults** desfaz tudo.

## System

- **Firmware**: as duas cópias do sistema no aparelho, qual está rodando, e **Restart into it** para usar a outra.
- **Updates**: veja [Atualizações](update.md).
- **Time**: os servidores de hora que o aparelho consulta. Os padrões servem para a maioria das pessoas.
- **Logs**: baixa um arquivo com os registros do aparelho. Anexe-o quando relatar um problema.
- **Restart and reset**: **Restart** e **Factory reset**, que apaga as
  configurações ([Recuperação](recovery.md)).
