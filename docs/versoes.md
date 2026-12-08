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
