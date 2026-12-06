# Rackside OS para o Comet Pro

Sistema operacional aberto e sem nuvem para o GL.iNet Comet Pro (GL-RM10).

O destino é um sistema montado inteiro a partir do fonte, sem nenhum programa fechado do fabricante. O
caminho até lá está em [docs/roteiro.md](docs/roteiro.md).

## Estado

Fase 1, a imagem de transição: a imagem oficial sem os componentes de nuvem. Gravada pela primeira vez
num aparelho em 2026-12-06 (só o rootfs, pelo `updateEngine` via recovery, configuração mantida): sobe,
a web responde e nenhum serviço de nuvem roda. Os testes de Wi-Fi, vídeo e telinha ainda estão em
andamento. Não use em produção.

## Como gerar a imagem de transição

Precisa de `podman` ou `docker`. O build roda num container Linux fixado pelo digest.

```sh
curl -LO https://fw.gl-inet.com/kvm/rm10/release/glkvm-RM10-1.10.3-1122-1795347044.img
./build.sh glkvm-RM10-1.10.3-1122-1795347044.img out/
```

O script confere o sha256 da imagem oficial (está em `config/base.env`) e recusa qualquer outro
arquivo. Na pasta de saída ficam a imagem nova, o sha256 dela e um diff da listagem de arquivos para
revisão. O build é reproduzível: a mesma imagem de entrada gera sempre o mesmo sha256.

## O que muda em relação à imagem oficial

Só o rootfs muda; bootloader, kernel e recovery ficam idênticos. A lista do que sai, com o motivo de
cada item, está em [docs/removidos.md](docs/removidos.md), e os caminhos exatos em
[config/remover.txt](config/remover.txt). O critério: sai o que fala com a infraestrutura do
fabricante sem o usuário escolher e o que não tem função para quem usa o KVM; fica o que o usuário liga
por escolha e tudo o que é padrão do PiKVM.

## Por que um script e não a imagem pronta

A imagem oficial contém programas fechados do fabricante (a interface web, a telinha, o motor de
vídeo WebRTC e outros) que não temos direito de redistribuir. O script deixa cada pessoa baixar a
imagem do próprio fabricante e publica só o nosso código, que é curto e auditável.

O limite disso precisa ficar claro: esta fase remove a nuvem, mas o código fechado do fabricante que
não fala com a nuvem continua rodando no aparelho. As fases seguintes montam o firmware inteiro a partir
do fonte (Buildroot, kernel, e o kvmd e a web do PiKVM original) e depois acrescentam os extras e a
telinha abertos, como pacotes desse sistema. A ordem está em [docs/roteiro.md](docs/roteiro.md). No fim, a
imagem pronta passa a ser publicada, com o fonte correspondente.

## Espelhos do fonte do fabricante

O fonte que o fabricante publica é espelhado em repositórios privados da organização
([config/espelhos.txt](config/espelhos.txt)). Um workflow semanal sincroniza sem nunca apagar: se a
origem reescrever ou apagar histórico, a versão antiga fica guardada em `preservado/<data>/`.
`scripts/espelhos-teste.sh` testa esse comportamento com repositórios locais.

## Recuperação

Se algo der errado, o aparelho volta à imagem oficial pelo modo de recuperação do U-Boot descrito pelo
fabricante: [How to unbrick KVM via U-Boot](https://docs.gl-inet.com/kvm/en/faq/how_to_unbrick_kvm_via_u-boot/).

## Licenças e créditos

O kvmd é um fork do PiKVM distribuído sob GPL-3.0; o kernel e o Buildroot são GPL-2.0. As alterações
feitas aqui em código dessas bases seguem a licença original de cada uma.
