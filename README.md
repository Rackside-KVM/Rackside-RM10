# Rackside RM10

Firmware sem nuvem para o GL.iNet Comet Pro (GL-RM10).

Este repositório guarda só scripts e documentação. O script parte da imagem oficial que você mesmo
baixa, confere o sha256 dela, remove os componentes de acesso remoto pela nuvem e monta uma imagem
nova na sua máquina. Nenhuma imagem, partição ou binário do fabricante é publicado aqui.

## Estado

Em desenvolvimento, ainda sem imagem testada no aparelho. Não use em produção.

## O que muda em relação à imagem oficial

A lista exata do que é removido ou desligado, com o motivo de cada item, fica em
[docs/removidos.md](docs/removidos.md) assim que a primeira versão estiver pronta.

## Recuperação

Se algo der errado, o aparelho volta à imagem oficial pelo modo de recuperação do U-Boot descrito
pelo fabricante: [How to unbrick KVM via U-Boot](https://docs.gl-inet.com/kvm/en/faq/how_to_unbrick_kvm_via_u-boot/).

## Licenças e créditos

O kvmd é um fork do PiKVM distribuído sob GPL-3.0; o kernel e o Buildroot são GPL-2.0. As alterações
feitas aqui em código dessas bases seguem a licença original de cada uma.
