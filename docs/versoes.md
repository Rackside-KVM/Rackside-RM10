# Versões e releases

- **Commits** seguem [Conventional Commits](https://www.conventionalcommits.org/): `feat(screen): ...`,
  `fix(extras): ...`, `docs: ...`, `ci: ...`. Escopos usados: `screen`, `extras`, `web`, `boot`, `system`,
  `build`. Mudança que quebra algo leva `!` (`feat(boot)!: ...`) ou `BREAKING CHANGE:` no corpo.
- **CI** (`.github/workflows/ci.yml`): a cada push no `main` e em PR, os testes do extras (Python) e os de
  unidade da telinha. A imagem (Buildroot, 1 a 2 horas) ainda não monta no CI; monta local com
  `scripts/sistema.sh`.
- **Release** (`.github/workflows/release.yml`): depois do CI verde no `main`, o semantic-release lê os
  commits desde a última tag. `feat` sobe o minor, `fix` e `perf` o patch, quebra o major (na série 0.x,
  `feat` sobe o minor). Ele cria a tag `vX.Y.Z` e a release no GitHub com as notas. Commits só de `docs`,
  `ci`, `test`, `chore` e `refactor` não geram release.
- **Versão na imagem**: `scripts/sistema.sh` lê `git describe`. No commit da tag, `VERSION_ID=X.Y.Z` no
  os-release; depois dela, `X.Y.Z-dev.N`. `BUILD_ID` segue sendo o commit (com `+` se havia mudança não
  commitada). A telinha (Aparelho) e a página System mostram os dois.
- **Imagem na release**: enquanto o CI não monta, a imagem montada local do commit da tag é anexada à
  release à mão.
- **Assinatura**: a release leva a imagem, `manifest.json` (nome, versão, build, arquivo, tamanho,
  SHA-256) e `manifest.json.sig`, assinatura ML-DSA-65 do manifest (pós-quântica, FIPS 204; OpenSSL 3.5 ou mais novo). `scripts/release-imagem.sh
  <rootfs.squashfs>` gera os três a partir da imagem montada no commit da tag e os anexa à release. A chave
  privada fica no Mac, em `~/.config/rackside/release-key-ml-dsa-65.pem` (fora do repositório; guarde uma cópia no
  gerenciador de senhas). A pública, `config/release-key.pub.pem`, vai em toda imagem
  (`/usr/share/rm10/release-key.pub.pem`).
- **Assinatura não tranca**: o firmware não é oficial, então o aparelho mostra se a imagem confere com a
  chave do projeto e instala a que não confere depois de um aviso e de a pessoa confirmar. Imagem baixada
  da release que veio assinada e não confere é recusada (download corrompido ou trocado no caminho);
  arquivo enviado à mão sem assinatura instala com o aviso.
- **Atualização pela web** (página System, Updates): o aparelho consulta a última release do repositório
  do `HOME_URL` uma vez por dia (dá para desligar), baixa a imagem, confere e instala na outra cópia, que
  sobe uma vez como teste; ou recebe um `.squashfs` enviado pela página. Enquanto o repositório for
  privado, a consulta precisa de um token do GitHub com leitura do conteúdo, salvo na mesma página.
- **Notificações**: o sino no topo da página do KVM (patch 0006 do kvmd) lista versão nova, versão que não
  subiu e relógio sem acertar. Dispensar um aviso vale até acontecer outra coisa.
