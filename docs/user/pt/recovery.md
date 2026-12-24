---
title: Recuperação
description: Restauração de fábrica, volta ao firmware original e como recuperar um aparelho que não liga.
---

# Recuperação

Do mais leve ao mais forte.

## Uma versão que não inicia

Não precisa fazer nada: o aparelho volta sozinho para a versão de antes (veja [Atualizações](update.md)).
O sino na barra de cima do KVM e a página **System** avisam que isso aconteceu, e o registro de
inicialização fica em **System**, **Logs**.

## Restauração de fábrica

Apaga as configurações e mantém o firmware: a senha web e a chave de dois fatores, as redes Wi-Fi e as
configurações de rede, o nome do aparelho e o fuso horário, o PIN da tela frontal, a privacidade da saída HDMI, o SSH
e as suas chaves, o console serial, a chave da mídia virtual, as configurações de atualização, o token do
GitHub e a contagem de códigos de aprovação errados (e a espera que ela causou). As chaves de host SSH do
aparelho e a chave e o certificado HTTPS dele também vão, para que quem teve acesso antes não possa se
passar pelo aparelho. Os registros e as duas cópias do sistema ficam. Se você escolheu `keep` na
instalação, as configurações do firmware da GL.iNet também ficam. Para apagar, entre por SSH como root e rode
`/usr/libexec/rm10/erase-stock-settings`.

- **Pela web**: **System**, **Factory reset**.
- **Pelo botão**: segure o botão de reset por 10 segundos. A tela frontal faz a contagem regressiva;
  soltar antes do fim cancela.

Depois do reinício, a web pede uma senha nova, com um código mostrado na tela frontal. Sem cabo de rede,
configure o Wi-Fi de novo na tela frontal (ou use **Pelo celular**).

O aparelho cria chaves novas nessa inicialização. O navegador avisa de um certificado que não conhece, e o
cliente SSH avisa que a chave do host mudou (`REMOTE HOST IDENTIFICATION HAS CHANGED`) até você remover a
linha antiga com `ssh-keygen -R <endereço>`. Os dois avisos são esperados depois de uma restauração.

## Uma nova senha da web com o botão de reset

Para quando a tela frontal não funciona e não sobrou outro jeito de entrar. Perdeu todos os jeitos de entrar:

1. Aperte o botão de reset 3 vezes rápido (cada aperto com menos de um segundo, e menos de 3 segundos entre eles).
   O aparelho limpa o acesso da web (a senha, a chave de dois fatores e as sessões abertas) e abre uma janela de dez minutos.
2. Abra o endereço do aparelho no navegador. A página de configuração pede os números.
3. Peça os números. A página mostra quantas vezes apertar.
4. Aperte o botão essa quantidade de vezes, como mostrado. A página pode mostrar um segundo número: aperte
   essa quantidade também.
5. Defina a nova senha.

A página prova que o navegador à sua frente é o que está junto do aparelho. Os apertos só valem nos dez minutos
depois da restauração, a partir de 5 segundos depois que a janela abre. Se a página disser "peça de novo", peça
de novo e use os novos números. Segurar por 10 segundos continua sendo a restauração de fábrica (acima).

## Apagar o acesso web

Para quem perdeu a senha da web ou o celular com a chave de dois fatores e quer entrar de novo sem apagar o
aparelho. Apaga só o acesso web: as senhas da web, do IPMI e do VNC, a chave de dois fatores e todas as sessões
web abertas (a transmissão de vídeo inclusive), e qualquer aprovação esperando um código, com os códigos errados e
as esperas das anteriores. Depois a web pede uma senha nova, com um código mostrado na tela frontal, como depois
de uma restauração de fábrica.

Fica tudo o mais: a rede e o Wi-Fi, o SSH e as chaves dele, o certificado HTTPS do aparelho (o navegador não avisa
de novo), os ajustes e o PIN da tela frontal, as duas cópias do sistema e a identidade do aparelho.

Só começa no aparelho, nunca pela web. Na tela frontal: toque no relógio, depois em **Aparelho** e na linha **WEB** (o
endereço), e segure **SEGURE PARA APAGAR** por 2 segundos. A tela mostra **APAGANDO** por cerca de 20 segundos e
depois **ACESSO WEB APAGADO**: abra o endereço, e a web pede uma senha nova com um código mostrado na tela
frontal. Soltar antes de 2 segundos cancela. Se não terminar, a tela diz o motivo: **SENHA NÃO ALTERADA** (não deu para começar ou parou
cedo; a senha e o 2FA ficaram; toque em **OK** e tente de novo, e se repetir, reinicie o aparelho), **NÃO TERMINOU** (parte do acesso web pode ter ficado; toque em **OK** e segure de
novo) ou **A WEB NÃO VOLTOU** (reinicie o aparelho). A ação pelo botão de reset chega em uma versão futura.

Se terminar com **NÃO TERMINOU** (por exemplo no passo da senha), o dois fatores já está desligado e a senha antiga
pode ainda funcionar: toque em **OK** e segure **SEGURE PARA APAGAR** de novo para terminar.

## De volta ao firmware do fabricante

O Rackside OS nunca muda o U-Boot do fabricante nem o modo de recuperação dele (só as imagens que o
U-Boot mostra, o logo a cada inicialização e o guia enquanto você segura o reset, que vêm da partição
`boot` do próprio sistema), então dá sempre para gravar o firmware oficial de volta: [How to unbrick KVM via U-Boot](https://docs.gl-inet.com/kvm/en/faq/how_to_unbrick_kvm_via_u-boot/)
(documentação da GL.iNet).

As configurações do firmware do fabricante só voltam se você escolheu `keep` na instalação
([Instalação](install.md)) e não apagou depois. O arquivo de firmware da GL.iNet também pode apagar a
partição de dados, e as configurações junto.

## Um aparelho que não liga de jeito nenhum

Uma versão nova que não sobe se desfaz sozinha: o aparelho volta para a cópia anterior. Se nenhuma das
duas cópias inicia, grave o firmware da GL.iNet de volta pelo modo de recuperação dela (acima) e instale o
Rackside OS de novo ([Instalação](install.md)). O arquivo de firmware da GL.iNet pode apagar a partição
de dados, e com ela as configurações do Rackside OS.
