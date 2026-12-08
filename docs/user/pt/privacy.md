---
title: Privacidade e segurança
description: Com quem o aparelho conversa na internet, o que protege a página web, a tela frontal e o Wi-Fi de configuração, e como as atualizações são conferidas.
---

# Privacidade e segurança

## Com quem o aparelho conversa

O Rackside OS não tem conta de fabricante nem nuvem. Por conta própria, o aparelho só fala com:

- **Servidores de hora**, para manter o relógio certo. Você pode trocá-los na página **Sistema**.
- **GitHub**, uma vez por dia, para ver se há uma versão nova, e só enquanto **Verificar atualizações uma vez por dia e mostrar nas notificações** estiver ligado. Você pode desligar na página **Sistema**.
- **O servidor STUN do Google**, a cada 10 segundos enquanto o aparelho está ligado, como o PiKVM faz.
  Ele só informa ao aparelho o endereço público dele, para que o vídeo chegue até você passando pelo
  roteador. O seu navegador também consulta esse servidor quando você abre o vídeo.

Todo o resto acontece na sua própria rede, entre o seu navegador e o aparelho.

## O que protege o aparelho

- **A página web** exige a sua senha. Não existe senha padrão: ela é criada com um código que só a tela
  frontal mostra ([Primeiro uso](first-start.md)).
- **A tela frontal** pode ser bloqueada com um PIN ([A tela frontal](front-screen.md)).
- **O Wi‑Fi de configuração** (**Pelo celular**) só liga pela tela frontal, usa uma senha nova a cada vez
  e fecha depois de 10 minutos.
- **O SSH** fica desligado até um administrador adicionar uma chave e ligá-lo, e nunca aceita senha.
- **O console serial** pelo USB fica desligado, a menos que um administrador o ligue.
- **As atualizações são assinadas.** O aparelho confere a assinatura de cada versão nova antes de
  instalar, e avisa você sobre um arquivo que não é assinado pelo projeto. Mesmo assim, deixa você
  instalar o seu: o aparelho é seu ([Atualizações](update.md)).

## Mantenha seguro

- Escolha uma senha web forte e deixe o aparelho em uma rede em que você confia.
- Não abra a página do aparelho para a internet. Para acessar de longe, use uma VPN até a sua rede.
- Instale as atualizações: elas corrigem problemas conforme eles são encontrados.

Para relatar um problema de segurança, veja a
[política de segurança](https://github.com/Rackside-KVM/Rackside-RM10/blob/main/SECURITY.md) do projeto.
