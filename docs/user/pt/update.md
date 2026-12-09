---
title: Atualizações
description: Como as atualizações funcionam, pela página web, pela tela frontal ou por um arquivo, com duas cópias do sistema, um início de teste e assinaturas.
---

# Atualizações

O aparelho guarda duas cópias do sistema, A e B. Uma atualização sempre vai para a cópia que não está
rodando. No próximo reinício, a versão nova inicia uma vez como teste; ela só fica se o KVM e as páginas web
subirem e continuarem funcionando por um minuto. Se ela não iniciar (ou se nada confirmar em 10 minutos), o aparelho volta
sozinho para a versão de antes e avisa você.

Cada versão traz o próprio kernel. Quando uma atualização muda o kernel, o aparelho reinicia mais uma vez
sozinho para colocá-lo no lugar, então a atualização leva cerca de um minuto a mais. Se o kernel novo não
iniciar, o aparelho volta para o anterior, com a versão anterior.

## Pela web

Abra **Sistema** na interface web (o índice do PiKVM, depois Sistema), na seção **Atualizações**.

1. **Verificar agora** pergunta ao GitHub qual é a versão mais nova que tem uma imagem do
   sistema. Com **Verificar atualizações uma vez por dia e mostrar nas notificações** ligado, o
   aparelho faz isso sozinho e o sino na barra de cima do KVM mostra uma versão nova.
2. **Baixar e instalar** baixa a imagem, confere a assinatura e instala na outra
   cópia.
3. **Reiniciar agora** inicia a versão nova. Fica cerca de um minuto sem vídeo, teclado e
   mouse.

Se o seu aparelho acompanha versões de um repositório privado (um fork privado, por exemplo), a
verificação precisa de um token do GitHub com acesso de leitura ao conteúdo: abra **Token do GitHub** em
**Atualizações** e salve. Ele fica no aparelho, e uma restauração de fábrica o apaga.

## Pela tela frontal

Na tela do aparelho, abra o menu, depois **Aparelho**, e toque na célula **Sistema** (a versão). Quando
há uma versão mais nova conhecida, o bloco Aparelho e a célula Sistema aparecem em âmbar.

- **Verificar** pergunta ao GitHub agora (o aparelho também verifica uma vez por dia).
- **Instalar** é segurado por 2 segundos. O aparelho baixa a imagem, confere a assinatura, instala na
  outra cópia e reinicia sozinho. O KVM continua funcionando durante o download; segurar
  **Cancelar** por 2 segundos interrompe.
- Uma imagem que não é assinada pelo projeto para antes de instalar e pede que você segure de novo.

Um token do GitHub, quando é preciso, é salvo na web, nunca digitado na tela.

## Por um arquivo

**Instalar de um arquivo…** aceita uma imagem de sistema `.squashfs` do seu
computador. Se for a imagem da última versão, aparece como **✓ Assinada**. Qualquer outra imagem
mostra um aviso; marque **Confio na origem deste arquivo** e
**Instalar mesmo assim** para instalar. Ela também inicia como teste.

## Assinada ou não

Cada versão tem um `manifest.json` (versão, build, tamanho, SHA-256) e um `manifest.json.sig`, uma
assinatura ML-DSA-65 (pós-quântica) feita com a chave do projeto. O aparelho confere a assinatura com a
chave pública que vem dentro do sistema. Um download de uma versão assinada que não bate com ela é
recusado: o arquivo foi danificado ou alterado no caminho. Veja [SECURITY.md](../../../SECURITY.md).

## Voltando

A outra cópia continua no aparelho. **Voltar para esta versão**, na versão de
antes em **Sistema**, inicia essa cópia uma vez e a mantém se ela subir.
