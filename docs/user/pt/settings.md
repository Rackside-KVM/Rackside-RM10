---
title: Configurações
description: As páginas web do próprio aparelho, Network, Privacy and ports, Identity e System, e o que cada ajuste faz.
---

# Configurações

Entre na página do aparelho. Ao lado de **KVM**, a página inicial tem as páginas do próprio aparelho.

## Network (rede)

- **Wi‑Fi**: procure redes, entre em uma (ou em uma oculta, pelo nome) e veja as salvas. Se uma rede nova
  não conectar em 30 segundos ou a senha estiver errada, o aparelho volta para a rede que tinha.
- **Cable** (cabo): automático (o mais comum), ou um endereço fixo com gateway e servidores DNS. Um endereço fixo
  que derrube o acesso à página se desfaz sozinho em 2 minutos, para que um erro de digitação não deixe
  você trancado do lado de fora.
- **Device name** (nome do aparelho): o nome dele na sua rede. Com `rackside`, a página fica em
  `https://rackside.local`.
- **Time zone** (fuso horário): um toque pega o fuso do seu navegador.

## Privacy and ports (privacidade e portas)

- **HDMI output** (saída HDMI): o que um monitor ligado na saída HDMI do aparelho mostra.
  **Always on** (sempre ligada), **Off while someone is watching** (desligada enquanto alguém assiste; fica escura enquanto alguém usa o KVM, para
  que quem está perto do rack não veja o seu trabalho) ou **Always off** (sempre desligada).
- **Front screen PIN** (PIN da tela frontal): mostra se a tela tem PIN e tem o **Remove PIN** (remover PIN), para quando
  alguém esqueceu.
- **Serial console over USB** (console serial pelo USB): para administradores. Acrescenta uma porta serial no mesmo cabo USB, para
  alcançar o aparelho quando a rede falha. Vem desligado e precisa de uma senha de root definida por SSH.

## Identity (identidade)

O que o outro computador enxerga do aparelho: um teclado, um mouse e um drive USB, e um monitor na porta
HDMI dele. A maioria das pessoas nunca muda isso. Alguns computadores e programas tratam de outro jeito
um aparelho chamado "PiKVM"; aqui você pode dar outros nomes. Aplicar reconecta o teclado e o mouse, ou
deixa a tela do computador escura por um instante. **Back to the defaults** (voltar ao padrão) desfaz tudo.

## System (sistema)

- **Firmware**: as duas cópias do sistema no aparelho, qual está rodando, e **Restart into it** (reiniciar
  nela) para usar a outra.
- **Updates** (atualizações): veja [Atualizações](update.md).
- **Time** (hora): os servidores de hora que o aparelho consulta. Os padrões servem para a maioria das pessoas.
- **Logs** (registros): baixa um arquivo com os registros do aparelho. Anexe-o quando relatar um problema.
- **Restart and reset** (reiniciar e restaurar): **Restart** (reiniciar) e **Factory reset** (restauração de fábrica), que apaga as
  configurações ([Recuperação](recovery.md)).
