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
- **Bridge Wi-Fi to the cable**: vem desligado. **Turn on** põe um aparelho ligado no cabo, como um Raspberry Pi,
  na mesma rede do Wi-Fi: o endereço dele vem do roteador dessa rede, e os dois lados se alcançam. A escolha
  fica salva. Só funciona com o Wi-Fi conectado: sem o adaptador, ou 20 segundos depois de a conexão cair, o
  cabo volta aos ajustes dele, e a ponte volta sozinha quando o Wi-Fi volta. Se o adaptador não estiver lá quando
  o aparelho inicia, ou o Wi-Fi não conectar em 5 minutos, a ponte se desliga e fica assim até você ligar de novo.
  Apertar o botão de reset 5 vezes rápido também desliga. Depois que um cabo é ligado, o aparelho procura um
  roteador nele por 15 segundos, e não faz a ponte se um responder. Só IPv4, e nomes como `raspberrypi.local`
  não atravessam: use o endereço, que a página mostra.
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
  entre e rode `passwd`. A página só mostra: liga e desliga na tela frontal (**Acesso**) ou por SSH.
  O [Comet PoE](comet-poe.md#console-serial-e-mídia-virtual) não tem tela: lá a página liga e desliga, com a
  aprovação do botão de reset.
- **Virtual media over USB**: se os drives virtuais (CD-ROM e flash) existem no cabo USB. Vem ligado. A
  página só mostra: liga e desliga na tela frontal (**Acesso**, pede um PIN) ou, por um administrador, por SSH
  (`/usr/libexec/rm10-extras/port-apply media on` ou `off`, como root). Desligar tira os drives do
  cabo; os dispositivos USB reconectam, então o teclado e o mouse caem por alguns segundos no outro
  computador, e um drive que estava conectado é desconectado. No Comet PoE a página também liga e desliga, com
  a aprovação do botão de reset.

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
