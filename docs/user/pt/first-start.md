---
title: Primeiro uso
description: Depois da instalação, ligue o aparelho na sua rede, abra a página web dele e crie a senha de admin com o código da tela frontal.
---

# Primeiro uso

Depois da instalação, o aparelho inicia sozinho. São três passos e ele está pronto: ligar na sua rede,
abrir a página dele e criar a sua senha.

## 1. Ligue na sua rede

**Com cabo.** Conecte no seu roteador ou switch. Não precisa fazer mais nada: o aparelho pega um endereço
sozinho.

**Com Wi‑Fi.** Se não houver cabo, depois de cerca de 30 segundos a tela frontal mostra **Sem rede** com
dois botões:

- **Manual** lista as redes por perto. Toque na sua e digite a senha na tela.
- **Pelo celular** liga um Wi‑Fi pequeno do próprio aparelho e mostra um código. Aponte a câmera do
  celular para entrar nele e depois leia o segundo código: uma página abre no seu celular, onde você
  escolhe sua rede e digita a senha com o teclado do celular.

Entrar na rede leva até 30 segundos. Se a senha estiver errada, a tela avisa e o aparelho continua na
rede de antes.

![A tela inicial: o endereço fica embaixo, à esquerda](../images/main-pt.png)

## 2. Abra a página dele

A tela inicial mostra o endereço do aparelho embaixo, à esquerda, algo como `192.168.1.187`. Digite no
navegador, ou abra `https://rackside.local` (esse nome funciona na maioria dos computadores e celulares).

Na primeira vez, o navegador avisa que a conexão não é privada. O aparelho cria o próprio certificado, e
os navegadores não o conhecem. Escolha continuar para a página (no Chrome: **Avançado** e depois
**Prosseguir**; no Safari: **Mostrar detalhes** e depois **acessar este site**).

## 3. Crie sua senha

Sem tela frontal (Comet PoE)? Use o botão de reset: [Comet PoE](comet-poe.md#crie-a-senha-com-o-botão-de-reset).

A página pede um código. Olhe a tela frontal: o código está lá e fica por 10 minutos.

![O código de configuração na tela frontal](../images/setupcode-pt.png)

1. Digite o código.
2. O usuário é `admin`. Escolha uma senha com 8 caracteres ou mais e digite duas vezes.
3. Se quiser, escolha seu fuso horário (a página sugere o que o seu navegador usa).
4. Clique em **Create password**. A página de login abre: entre com `admin` e a sua senha.

> **Por que um código na tela?** Só quem está diante do aparelho consegue ver. Ninguém mais na sua rede
> pode tomar o aparelho antes de você.

## Se a página não abrir

- Confira se o seu computador está na mesma rede do aparelho.
- Digite o endereço exatamente como a tela mostra, com `https://` na frente.
- Desligue VPN ou proxy enquanto configura.
- Continua sem abrir? Veja [Algo deu errado](troubleshooting.md).

Próximo: [Usando o KVM](using-the-kvm.md).
