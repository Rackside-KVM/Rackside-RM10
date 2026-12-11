---
title: Configurações
description: As páginas web do próprio aparelho, Rede, Privacidade e portas, Identidade e Sistema, e o que cada ajuste faz.
---

# Configurações

Entre na página do aparelho. Ao lado de **KVM**, a página inicial tem as páginas do próprio aparelho.

## Rede

- **Wi‑Fi**: procure redes, entre em uma (ou em uma oculta, pelo nome) e veja as salvas. Se uma rede nova
  não conectar em 30 segundos ou a senha estiver errada, o aparelho volta para a rede que tinha.
- **Cabo**: automático (o mais comum), ou um endereço fixo com gateway e servidores DNS. Um endereço fixo
  que derrube o acesso à página se desfaz sozinho em 2 minutos, para que um erro de digitação não deixe
  você trancado do lado de fora. Reiniciar antes de a página confirmar também desfaz a mudança.
- **Nome do aparelho**: o nome dele na sua rede. Com `rackside`, a página fica em
  `https://rackside.local`.
- **Fuso horário**: um toque pega o fuso do seu navegador.

## Privacidade e portas

- **Saída HDMI**: o que um monitor ligado na saída HDMI do aparelho mostra.
  **Sempre aberta**, **Fechada enquanto alguém assiste** (fica escura enquanto alguém usa o KVM, para
  que quem está perto do rack não veja o seu trabalho) ou **Sempre fechada**.
- **PIN da tela frontal**: mostra se a tela tem PIN e tem o **Remover PIN**, para quando
  alguém esqueceu.
- **SSH**: para administradores. Uma linha de comando no aparelho pela rede. Vem desligado e só aceita as
  chaves listadas ali, nunca senha: cole a sua chave pública (a linha de `~/.ssh/id_ed25519.pub`),
  **Adicionar chave**, e depois ligue. Remover a última chave desliga o SSH.
- **Console serial pelo USB**: para administradores. Acrescenta uma porta serial no mesmo cabo USB, para
  alcançar o aparelho quando a rede falha. Vem desligado e precisa de uma senha de root: ligue o SSH,
  entre e rode `passwd`.

## Identidade

O que o outro computador enxerga do aparelho: um teclado, um mouse e um drive USB, e um monitor na porta
HDMI dele. A maioria das pessoas nunca muda isso. Alguns computadores e programas tratam de outro jeito
um aparelho chamado "PiKVM"; aqui você pode dar outros nomes, escolher um **Perfil pré-definido**,
alternar o **Modo do mouse** entre **Absoluto + relativo (padrão)** e **Somente relativo**, desativar
**Expor unidade virtual (armazenamento em massa)** ou outras funções USB não-HID, mudar o **Estilo do
movimento automático (jiggler)** para **Natural (humanizado)** ou ajustar velocidade/potência/versão
USB e descritores HID personalizados em **Avançado: Gadget USB e descritores HID personalizados**
(deixar **Número de série** em branco omite o número). Todos os ajustes e arquivos de
descritores ficam na partição de dados e sobrevivem a atualizações do sistema. Com um monitor na saída
HDMI do aparelho
e nenhum nome definido aqui, o computador vê o nome e as cores desse monitor e usa o perfil de cor dele.
Aplicar reconecta o teclado e o mouse, ou
deixa a tela do computador escura por um instante. **Voltar ao padrão** desfaz tudo.

## Sistema

- **Firmware**: as duas cópias do sistema no aparelho, qual está rodando, e **Reiniciar nela** para usar a outra.
- **Atualizações**: veja [Atualizações](update.md).
- **Hora**: os servidores de hora que o aparelho consulta. Os padrões servem para a maioria das pessoas.
- **Registros**: baixa um arquivo com os registros do aparelho. Anexe-o quando relatar um problema.
- **Reiniciar e restaurar**: **Reiniciar** e **Restaurar padrão**, que apaga as
  configurações ([Recuperação](recovery.md)).
