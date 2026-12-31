---
title: Privacidade e segurança
description: Com quem o aparelho conversa na internet, o que protege a página web, a tela frontal e o Wi-Fi de configuração, e como as atualizações são conferidas.
---

# Privacidade e segurança

## Com quem o aparelho conversa

O Rackside OS não tem conta de fabricante nem nuvem. Por conta própria, o aparelho só fala com:

- **Servidores de hora**, para manter o relógio certo. Você pode trocá-los na página **System**.
- **GitHub**, uma vez por dia, para ver se há uma versão nova, e só enquanto **Check for updates once a day and show them in the notifications** estiver ligado. Você pode desligar na página **System**.
- **O servidor STUN do Google**, a cada 10 segundos enquanto o aparelho está ligado, como o PiKVM faz.
  Ele só informa ao aparelho o endereço público dele, para que o vídeo chegue até você passando pelo
  roteador. O seu navegador também consulta esse servidor quando você abre o vídeo.

Todo o resto acontece na sua própria rede, entre o seu navegador e o aparelho.

## O que protege o aparelho

- **A página web** exige a sua senha. Não existe senha padrão: ela é criada com um código que só a tela
  frontal mostra ([Primeiro uso](first-start.md)).
- **O login em dois fatores** (opcional) faz o login pedir também um código de um aplicativo no seu
  celular (veja abaixo).
- **A tela frontal** pode ser bloqueada com um PIN ([A tela frontal](front-screen.md)).
- **O Wi‑Fi de configuração** (**Pelo celular**) só liga pela tela frontal, usa uma senha nova a cada vez
  e fecha depois de 10 minutos.
- **O SSH** fica desligado até um administrador adicionar uma chave e ligá-lo, e nunca aceita senha. Adicionar uma chave pela web exige um código mostrado na tela frontal (veja abaixo).
- **O console serial** pelo USB fica desligado, a menos que um administrador o ligue, na tela frontal (com um PIN) ou por SSH. Na web não, exceto num aparelho sem tela frontal, com o botão de reset ([Comet PoE](comet-poe.md#console-serial-e-mídia-virtual)). Exige uma senha
  de root com pelo menos 12 caracteres. Depois de 10 sessões de login que falharam, ele se desliga
  sozinho e o sino avisa, para que o computador conectado não fique tentando adivinhar.
- **A mídia virtual** (os drives no cabo USB) pode ser tirada do cabo na tela frontal, com um PIN, ou por um administrador por SSH. Na web não, exceto num aparelho sem tela frontal, com o botão de reset ([Comet PoE](comet-poe.md#console-serial-e-mídia-virtual)).
- **As atualizações são assinadas.** O aparelho confere a assinatura de cada versão nova antes de
  instalar, e avisa você sobre um arquivo que não é assinado pelo projeto. Mesmo assim, deixa você
  instalar o seu: o aparelho é seu ([Atualizações](update.md)).

## Login em dois fatores

Com ele ligado, a senha sozinha não entra: o login pede também um código de 6 dígitos que um aplicativo
autenticador no seu celular gera (Aegis, 2FAS, Google Authenticator, 1Password e outros).

Para ligar, abra **Privacy and ports**, ache **Two-factor login** e aperte **Turn on**. Leia o QR
code com o aplicativo (ou digite a chave à mão), digite o código que o aplicativo mostra e aperte
**Check and turn on**. Nada muda até um código conferir, então um engano não deixa você de fora.

- Na página de login, digite o código no campo **2FA code**.
- Aplicativos e scripts que entram na API com a senha, e o VNC com nome de usuário, colocam o código no
  fim da senha: com a senha `minha-senha` e o código `123456`, eles enviam `minha-senha123456`. O VNC com
  senha e o IPMI usam senhas próprias e não são cobertos pelo login em dois fatores.
- O código depende do relógio. O aparelho acerta o relógio por um servidor de hora; a página avisa quando
  isso ainda não aconteceu (veja os servidores de hora na página **System**). Ele não tem relógio com
  bateria, então depois de reiniciar o login só aceita códigos quando um servidor de hora responde. Em
  uma rede sem acesso à internet, defina um servidor de hora local na página **System** antes de ligar. Um
  relógio errado no celular também faz os códigos falharem.
- Para desligar, aperte **Turn off** na mesma página e digite o código que o aplicativo mostra agora. Estar
  logado não basta para desligar nessa página. Nem dá para contornar passando pelo root: adicionar uma chave
  SSH e instalar uma atualização que não é assinada pelo projeto exigem um código mostrado na tela frontal do
  aparelho, então alguém precisa estar junto dele. Um reset de fábrica pela web também apaga a chave, mas apaga
  a senha da web junto, e o próximo login pede um código da tela frontal. Saia da conta em computadores
  compartilhados.
- Perdeu o celular e saiu da conta? Segure o botão reset por 10 segundos: o reset de fábrica apaga a
  chave ([Recuperação](recovery.md)). Pelo SSH como root, `/usr/libexec/rm10-extras/auth-apply totp-off` (ou
  `kvmd-totp del`) desliga sem código e sem apagar mais nada.

## Chaves SSH

O SSH aceita só chaves, nunca senha. Quem tem uma das chaves listadas em **Privacy and ports** controla o
aparelho por inteiro, então adicionar uma exige alguém junto ao aparelho:

1. Em **Privacy and ports**, cole a chave pública (o arquivo `.pub`) em **SSH** e aperte **Add key**.
2. A tela frontal acorda e mostra um código de 6 dígitos, o começo e o fim da impressão digital da chave e o
   comentário dela. Confira a impressão digital com a sua chave (`ssh-keygen -lf key.pub`).
3. Digite o código na caixa da página e aperte **Confirm**. O código vale uma vez, para aquela chave, por
   5 minutos. Três códigos errados gastam o pedido, e a cada vez o próximo pedido espera mais (até um dia, depois de dez seguidos). Reiniciar não
   recomeça a espera: ela continua do tempo que faltava, e uma espera que você já cumpriu não volta. Depois da espera de um dia, o próximo
   pedido gasto custa uma hora, não outro dia. **Recusar** na tela cancela.

Um aparelho sem tela frontal pede apertos do botão de reset em vez de um código
([Comet PoE](comet-poe.md#adicione-uma-chave-ssh)).

Digite o código só na página onde você pediu a chave, e nunca o leia para ninguém. O comentário é um rótulo que o
dono da chave escreveu, não prova de quem ela é: o aparelho mostra um `?` no lugar de qualquer caractere que não
possa desenhar com segurança, cortado em 64 caracteres na página (a tela da frente, que tem uma linha de cerca de 25 caracteres para ele, pode cortar mais), e a chave é adicionada com o comentário inteiro. **Depois**
na tela esconde o código sem recusar o pedido; ele continua valendo pelos 5 minutos. Remover uma chave, ou ligar e desligar o SSH com chaves já
cadastradas, não pede código. Um administrador logado por SSH como root adiciona chave sem código.

**As chaves adicionadas pela web antes desta versão não foram aprovadas no aparelho.** Abra **Privacy and ports**
e revise a lista: remova as que você não conhece.

O login da web também pode remover o PIN da tela frontal (para PIN perdido), então o PIN não impede quem tem a senha
da web de pedir uma chave; o código ainda precisa ser digitado por alguém que consiga ler a tela.

## Mantenha seguro

- Escolha uma senha web forte e deixe o aparelho em uma rede em que você confia.
- Não abra a página do aparelho para a internet. Para acessar de longe, use uma VPN até a sua rede.
- Instale as atualizações: elas corrigem problemas conforme eles são encontrados.

Para relatar um problema de segurança, veja a
[política de segurança](https://github.com/Rackside-KVM/Rackside-RM10/blob/main/SECURITY.md) do projeto.
