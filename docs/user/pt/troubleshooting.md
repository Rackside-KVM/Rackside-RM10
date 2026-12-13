---
title: Algo deu errado
description: Soluções para problemas comuns, sem endereço, a página não abre, sem imagem, teclado ou mouse não funcionam, drive virtual recusado, Wi-Fi não conecta, senha ou PIN esquecidos, atualização que voltou.
---

# Algo deu errado

## O aparelho está sem endereço

A tela frontal mostra **Sem rede**, ou a rede aparece em vermelho na tela inicial.

- Com cabo: confira se ele está ligado a um roteador ou switch que dá endereços (a maioria dá).
- Com Wi‑Fi: toque na rede na tela e escolha **Manual** ou **Pelo celular** para entrar de novo.

## A página não abre

- Use o endereço que a tela frontal mostra, com `https://` na frente.
- Seu computador precisa estar na mesma rede do aparelho. Redes Wi‑Fi de visitantes costumam isolar os
  aparelhos uns dos outros.
- Desligue VPN ou proxy.
- O navegador avisa sobre o certificado: isso é esperado, continue para a página
  ([Primeiro uso](first-start.md)).

## Sem imagem

- A **Entrada HDMI** da tela frontal diz **Sem sinal**: confira o cabo HDMI e toque em **Acordar**, caso
  o computador esteja dormindo.
- **A tela está apagada** e a imagem está preta: o monitor do computador entrou em repouso. Toque em
  **Acordar**, ou aperte uma tecla no navegador.

## O teclado ou o mouse não funciona

- Confira o cabo USB entre o aparelho e o computador e tente outra porta USB. Alguns cabos levam só
  energia.
- Trocar um drive virtual entre CD e flash, ou ligar e desligar a mídia virtual ou o console serial na
  tela frontal, reconecta o USB por alguns segundos.

## Um drive virtual não aparece

- No Mac, desbloqueie a tela: um Mac bloqueado recusa drives novos.
- Para iniciar por ele, escolha-o no menu de boot do computador.
- Veja [Usando o KVM](using-the-kvm.md).

## O Wi‑Fi não conecta

- A tela diz que a senha está errada: digite de novo; as senhas diferenciam maiúsculas de minúsculas.
- Redes que pedem nome de usuário além da senha (redes de empresas) não são suportadas. Use um cabo.

## Esqueci a senha da web

Segure o botão de reset por 10 segundos com o aparelho ligado. Isso apaga todas as configurações, e
depois a página pede uma senha nova com um código na tela frontal ([Recuperação](recovery.md)).

## Esqueci o PIN da tela frontal

Entre na web, abra **Privacy and ports** e escolha **Remove PIN**.
Se você também não tem a senha da web, a restauração de fábrica acima remove as duas.

## Uma atualização voltou para a versão de antes

A versão nova não iniciou direito, então o aparelho voltou sozinho. Nada se perdeu. Baixe os registros
(**System**, **Logs**) e relate na página do projeto no GitHub.

## O aparelho não liga de jeito nenhum

Veja [Recuperação](recovery.md): a recuperação da GL.iNet grava o firmware dela de volta, e depois é só fazer a [Instalação](install.md) de novo.
