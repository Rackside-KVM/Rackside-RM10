---
title: Configurações
description: As páginas web do próprio aparelho, Network, Privacy and ports e System, e o que cada ajuste faz.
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
- **Fast video modes**: vem desligado. Ligado, o outro computador ou console também pode mandar 4K a 60 Hz e
  1080p a 120 Hz, se o monitor da saída HDMI aceitar (ou se não houver monitor). O monitor recebe o 4K a 60 Hz
  inteiro, e a web recebe em 1080p a 60 quadros por segundo. Bom para jogos; para texto, deixe
  desligado e a web tem 4K a 30. A tela apaga por alguns segundos quando você muda, e o modo novo se
  escolhe no outro computador.
- **Front screen PIN**: mostra se a tela tem PIN e tem o **Remove PIN**, para quando
  alguém esqueceu.
- **SSH**: para administradores. Uma linha de comando no aparelho pela rede. Vem desligado e só aceita as
  chaves listadas ali, nunca senha: cole a sua chave pública (a linha de `~/.ssh/id_ed25519.pub`),
  **Add key**, e depois ligue. Remover a última chave desliga o SSH.
- **Serial console over USB**: para administradores. Acrescenta uma porta serial no mesmo cabo USB, para
  alcançar o aparelho quando a rede falha. Vem desligado e precisa de uma senha de root: ligue o SSH,
  entre e rode `passwd`. A página só mostra: liga e desliga na tela frontal (**Acesso**) ou por SSH.
- **Virtual media over USB**: se os drives virtuais (CD-ROM e flash) existem no cabo USB. Vem ligado. A
  página só mostra: liga e desliga na tela frontal (**Acesso**, pede um PIN) ou, por um administrador, por SSH
  (`/usr/libexec/rm10-extras/port-apply media on` ou `off`, como root). Desligar tira os drives do
  cabo; os dispositivos USB reconectam, então o teclado e o mouse caem por alguns segundos no outro
  computador, e um drive que estava conectado é desconectado.

## O que o outro computador enxerga

O aparelho se mostra ao outro computador como o dispositivo USB padrão do PiKVM (um teclado, um mouse e
os drives virtuais) e, na porta HDMI dele, como o monitor ligado à saída HDMI do aparelho (o nome e o
perfil de cor), ou como a tela do chip de captura quando não há monitor. Como no PiKVM, não existe página
web para mudar isso: só o root, por SSH, muda a identidade USB (o `override.yaml` do kvmd).

## System

- **Firmware**: as duas cópias do sistema no aparelho, qual está rodando, e **Restart into it** para usar a outra.
- **Updates**: veja [Atualizações](update.md).
- **Time**: os servidores de hora que o aparelho consulta. Os padrões servem para a maioria das pessoas.
- **Logs**: baixa um arquivo com os registros do aparelho. Anexe-o quando relatar um problema.
- **Restart and reset**: **Restart** e **Factory reset**, que apaga as
  configurações ([Recuperação](recovery.md)).
