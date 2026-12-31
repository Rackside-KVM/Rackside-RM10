---
title: Instalação
description: Instale o Rackside OS num aparelho com o firmware da GL.iNet, com um comando por SSH de um computador na mesma rede.
---

# Instalação

> Esta página é para o Comet Pro (RM10). Para o Comet PoE, veja [Comet PoE (RM1PE)](comet-poe.md).

O Rackside OS é instalado a partir do firmware que vem no aparelho. Você precisa do aparelho com o
firmware da GL.iNet, ligado a uma rede com internet, e de um computador na mesma rede com um terminal
(macOS, Linux, ou Windows com o `ssh` que já vem nele). Leva uns cinco minutos.

1. Descubra o endereço do aparelho: a tela frontal e a página web da GL.iNet mostram.
2. No computador, rode (com o endereço do aparelho no lugar de `<endereço>`):

   ```sh
   ssh -t root@<endereço> 'curl -fsSLo /tmp/install.sh https://rackside-kvm.github.io/install.sh && sh /tmp/install.sh'
   ```

   A senha é a da página web da GL.iNet.
3. O instalador confere que está num Comet Pro (RM10) com o firmware da GL.iNet, acha a versão mais nova
   e confere a assinatura dela. Depois diz o que vai mudar e espera você digitar `yes`, e então `keep` ou
   `erase` para as configurações do firmware da GL.iNet (abaixo).
4. Ele baixa a versão (uns 45 MB), grava e reinicia o aparelho. Não desligue o aparelho enquanto isso.
5. A tela frontal mostra então o código para criar a senha da web ([Primeiro uso](first-start.md)).

O que muda e o que fica:

- Ele grava duas coisas: a imagem do sistema, como um arquivo na partição de dados do aparelho, e a
  partição `boot` do Rackside OS (o kernel e o início do sistema). Ele nunca grava o U-Boot, o modo de
  recuperação dele, o loader, a tabela de partições nem a partição onde fica o sistema da GL.iNet.
- Antes de gravar qualquer coisa, ele confere a assinatura pós-quântica da versão (ML-DSA-65) com a chave
  do projeto, que vem dentro do instalador, e o SHA-256 de cada arquivo. Se algo não bate, ele para, e o
  aparelho continua com o firmware da GL.iNet.
- As configurações do firmware da GL.iNet não são trazidas: o Rackside OS começa como depois de uma
  restauração de fábrica.
- Essas configurações continuam na partição de dados: as senhas, as redes Wi-Fi, as chaves SSH, o vínculo
  com a nuvem da GL.iNet e os logs dela em `/userdata/log`. O instalador pergunta o que fazer com elas:
  - `keep`: elas ficam, e voltam se você voltar para o firmware da GL.iNet, a não ser que o arquivo de
    firmware dela apague a partição de dados (ainda não testado).
  - `erase`: o Rackside OS apaga no primeiro início. Não dá para desfazer. Se você voltar para o firmware da
    GL.iNet, ele começa com as configurações padrão. Os arquivos que você colocou na unidade de mídia virtual
    não são tocados.
- A restauração de fábrica do Rackside OS não apaga as configurações que você manteve. Para apagar depois,
  entre por SSH como root e rode `/usr/libexec/rm10/erase-stock-settings`.
- Para ler o instalador antes de ele rodar, baixe primeiro (`curl -fsSLO https://rackside-kvm.github.io/install.sh`),
  leia, depois copie para o aparelho e rode com `sh`. É um script de shell curto.
- Depois do primeiro início, as atualizações vêm do próprio Rackside OS ([Atualizações](update.md)).

Para voltar ao firmware da GL.iNet, use o modo de recuperação da própria GL.iNet com o arquivo de firmware
da GL.iNet ([Recuperação](recovery.md)).
