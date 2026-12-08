---
title: Instalação
description: Instale o Rackside OS pelo modo de recuperação do próprio fabricante, com um computador, um cabo de rede e o arquivo de instalação.
---

# Instalação

O Rackside OS é instalado pelo modo de recuperação que o fabricante já colocou no aparelho. Você precisa
de um computador com um cabo de rede ligado ao aparelho e do arquivo de instalação
`rackside-os-rm10-X.Y.Z-install.img`, que fica nas versões publicadas do projeto. Os mesmos passos
recuperam um aparelho que não liga.

1. Desligue o aparelho e conecte o computador direto na porta de rede dele, com um cabo (um adaptador de
   rede USB serve se o computador não tiver porta).
2. Segure o botão de reset (o furinho) e ligue o aparelho na tomada. Continue segurando por cerca de 5
   segundos, até a tela frontal mandar você soltar.
3. Configure a rede cabeada do computador à mão: endereço `192.168.1.2`, máscara `255.255.255.0`,
   roteador `192.168.1.1`.
4. Abra `http://192.168.1.1` (desligue VPN ou proxy se a página não carregar). A página de atualização
   de firmware do fabricante vai abrir.
5. Escolha o arquivo de instalação e clique em **Update firmware** (atualizar firmware). O aparelho grava
   o arquivo e reinicia sozinho em cerca de 3 minutos. Não desligue nesse tempo.
6. Volte a rede do computador para automática e ligue o aparelho na sua rede.
7. No primeiro uso, o Rackside OS se copia para o lugar certo e inicia. Depois disso, a tela frontal
   mostra o código para criar a senha web.

Estes são os passos de recuperação do próprio fabricante ([GL.iNet: How to unbrick KVM via U-Boot](https://docs.gl-inet.com/kvm/en/faq/how_to_unbrick_kvm_via_u-boot/)),
com o arquivo de instalação do Rackside OS no lugar do firmware do fabricante.

O que muda e o que fica:

- São gravadas as partições `boot` e `rootfs` do aparelho, mais o carregador e a tabela de partições
  do próprio fabricante, os mesmos bytes que o aparelho já tem. O U-Boot e o modo de recuperação dele
  nunca mudam, então dá sempre para gravar o firmware oficial de volta do mesmo jeito
  ([Recuperação](recovery.md)). Só mudam as imagens que o U-Boot mostra enquanto você segura o reset:
  elas vêm da partição `boot`, que agora é nossa.
- As configurações do firmware do fabricante não são aproveitadas: o Rackside OS começa como depois de
  uma restauração de fábrica.
- O arquivo de instalação não é assinado pelo fabricante; o modo de recuperação do fabricante não exige
  isso. Já a página web de atualização do fabricante recusa qualquer arquivo que ele não tenha
  assinado, então ela não serve para instalar o Rackside OS.
- Depois do primeiro uso, as atualizações vêm do próprio Rackside OS ([Atualizações](update.md)).

O sistema fica em duas cópias na partição de dados; o primeiro início de uma cópia nova é um teste, e o
aparelho volta para a anterior se ela não subir.
