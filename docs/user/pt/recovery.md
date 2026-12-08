---
title: Recuperação
description: Restauração de fábrica, volta ao firmware original e como recuperar um aparelho que não liga.
---

# Recuperação

Do mais leve ao mais forte.

## Uma versão que não inicia

Não precisa fazer nada: o aparelho volta sozinho para a versão de antes (veja [Atualizações](update.md)).
O sino na barra de cima do KVM e a página **Sistema** avisam que isso aconteceu, e o registro de
inicialização fica em **Sistema**, **Registros**.

## Restauração de fábrica

Apaga as configurações e mantém o firmware: a senha web e a chave de dois fatores, as redes Wi-Fi e as
configurações de rede, o nome do aparelho e o fuso horário, o PIN da tela frontal, a identidade de USB e
de tela, a privacidade da saída HDMI, o SSH e as suas chaves, o console serial, e as configurações de atualização e o token do
GitHub. O certificado HTTPS, os registros e as duas cópias do sistema ficam.

- **Pela web**: **Sistema**, **Restaurar padrão**.
- **Pelo botão**: segure o botão de reset por 10 segundos. A tela frontal faz a contagem regressiva;
  soltar antes do fim cancela.

Depois do reinício, a web pede uma senha nova, com um código mostrado na tela frontal. Sem cabo de rede,
configure o Wi-Fi de novo na tela frontal (ou use **Pelo celular**).

## De volta ao firmware do fabricante

O Rackside OS nunca muda o U-Boot do fabricante nem o modo de recuperação dele (só as imagens que o
U-Boot mostra enquanto você segura o reset, que vêm da partição `boot` do próprio sistema), então dá
sempre para gravar o firmware oficial de volta: [How to unbrick KVM via U-Boot](https://docs.gl-inet.com/kvm/en/faq/how_to_unbrick_kvm_via_u-boot/)
(documentação da GL.iNet).

## Um aparelho que não liga de jeito nenhum

O mesmo modo de recuperação aceita o arquivo de instalação do Rackside OS: siga a [Instalação](install.md).
Ele reescreve o sistema e mantém as suas configurações do Rackside OS e as duas cópias na partição de dados; a versão
instalada passa a ser a que inicia.
