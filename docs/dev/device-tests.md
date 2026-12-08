# O que falta testar no aparelho

Testes que só dá para fazer com o aparelho na mão: toque, botão, celular, cabo, outro computador. O que já
foi conferido por SSH, simulador ou teste automático não entra aqui. Ao testar, marque o item e conte o
que viu; o rastreio (frente `rackside-os`) fecha cada parte com o seu sim.

## Telinha

- [x] **Pelo celular** (#26, testado pelo usuário em 2026-12-08): em Sem rede ou no topo do Wi-Fi, tocar Pelo celular.
  - O passo 1 mostra um QR; a câmera do celular oferece entrar em `RACKSIDE-xxxx`.
  - Ao entrar, a telinha vai para o passo 2 e o celular abre a página sozinho (se não abrir, ler o QR do
    passo 2 ou abrir `10.42.0.1`).
  - Na página: a lista de redes, escolher uma, digitar a senha. A telinha mostra Entrando e depois
    Conectado ou Não entrou. Com senha errada, Tentar de novo volta ao passo do celular.
  - Depois de conectar, a página mostra o endereço novo e o Wi-Fi do aparelho some em uns 30 s.
  - O X fecha o Wi-Fi do aparelho na hora.
- [ ] **Créditos** (#34): a lista rola com o dedo.
- [ ] **Rede**: cabo desligado mostra Desconectado; com cabo, o endereço; o topo mostra `rackside.local`.
- [ ] **Acordar** (#35): com o computador dormindo, a prévia mostra A tela está apagada (imagem toda
  preta) ou Sem sinal, e Acordar acorda o computador.
- [ ] **Prévia ao vivo** (#35): abrir pelo toque, ver a imagem andando.
- [ ] **Fuso horário**: Tela, Fuso horário, escolher região e cidade; o relógio da home muda.
- [ ] **PIN**: criar um PIN em Tela, esperar a telinha apagar, ver o teclado pedindo o PIN ao acordar.
  O voltar do teclado ao criar o PIN fica.
- [ ] **Console serial na telinha** (#29): a chave só funciona com PIN.
- [ ] **Wi-Fi pela telinha**: entrar numa rede com senha pelo teclado da tela.
- [ ] **Código da primeira senha**: aparece na telinha quando a web pede (só depois de um reset).

## Botão reset

- [ ] Segurar 3 ou 4 s e soltar: a contagem aparece e some, nada é apagado.
- [ ] Segurar 10 s (apaga as configurações: senha da web, Wi-Fi, rede, PIN): o aparelho reinicia, a web
  pede senha nova com o código da telinha. No aparelho de desenvolvimento as chaves SSH ficam. Depois
  disso o Wi-Fi precisa ser configurado de novo (pela telinha ou Pelo celular).

## Boot

- [ ] **Telas do U-Boot**: com o aparelho desligado, segurar o reset e ligar. A tela mostra o guia do
  botão de recuperação como antes (as imagens agora vêm do nosso `boot.img`; os logotipos da GL.iNet não
  aparecem mais no boot). Soltar sem chegar ao modo de recuperação.
- [ ] **Reinício pela telinha ou pela web**: volta ao Rackside OS, não ao sistema da GL.iNet.

## Web

- [ ] **Remover PIN** na página Privacy and ports, com a telinha travada no teclado de PIN: ela destrava em
  uns 3 s.
- [ ] **Screenshot** (#17) e **1080p60 fluido** no navegador (#18); **resolução automática** ao trocar a
  resolução do computador (#16).
- [ ] **Mídia virtual** (#32): trocar ISO e imagem de disco pela web com o Mac desbloqueado.
- [ ] **Página /legal** logado (#34).
- [ ] **Segunda rede Wi-Fi** salva pela página de rede (#25).
- [ ] **Página System** no navegador: as duas versões, o relógio andando, salvar e limpar servidores de
  hora, baixar os logs e abrir o .tar.gz, e Restaurar padrão de fábrica (mesmo efeito do botão de 10 s).
  Voltar à versão anterior, Reiniciar, servidores de hora e logs eu já testei pela API.

## Rede

- [ ] **Cabo** (#2, #23): ligar o cabo com o Wi-Fi ativo; o cabo vira a rota preferida e o aparelho segue
  em `rackside.local`.

## Para fechar no rastreio

Itens prontos que esperam só o seu sim: nginx do nginx.org (#21), marca vinda de `config/marca.env` com
os títulos da web ainda "PiKVM" (#20), vídeo pelo Janus (#14).
