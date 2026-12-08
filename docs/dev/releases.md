# Versions and releases

- **Commits** follow [Conventional Commits](https://www.conventionalcommits.org/): `feat(screen): ...`,
  `fix(extras): ...`, `docs: ...`, `ci: ...`. Scopes used: `screen`, `extras`, `web`, `boot`, `system`,
  `build`. A change that breaks something takes `!` (`feat(boot)!: ...`) or `BREAKING CHANGE:` in the
  body.
- **CI** (`.github/workflows/ci.yml`): on every push to `main` and on PRs, the extras tests (Python) and
  the front screen unit tests. The image (Buildroot, 1 to 2 hours) does not build in CI yet; it builds
  locally with `scripts/build-os.sh`.
- **Release** (`.github/workflows/release.yml`): after green CI on `main`, semantic-release reads the
  commits since the last tag. `feat` bumps the minor, `fix` and `perf` the patch, a breaking change the
  major (in the 0.x series, `feat` bumps the minor). It creates the tag `vX.Y.Z` and the GitHub release
  with the notes. Commits that are only `docs`, `ci`, `test`, `chore` and `refactor` do not produce a
  release.
- **Version in the image**: `scripts/build-os.sh` reads `git describe`. On the tag's commit,
  `VERSION_ID=X.Y.Z` in os-release; N commits after it, `X.Y.(Z+1)-dev.N`, a pre-release of the next
  patch, so it sorts after the tag (as `X.Y.Z-dev.N` it would sort before, and the updater would offer the
  older tag as newer). `BUILD_ID` stays the commit (with `+` if
  there was an uncommitted change). The front screen (Device) and the System page show both.
- **Image in the release**: while CI does not build it, the image built locally from the tag's commit is
  attached to the release by hand. It is a complete system, so it contains the OEM layer (the vendor's
  Wi-Fi firmware, Rockchip media libraries and U-Boot screens, credited to GL.iNet and Rockchip); the
  source repository does not.
- **Sources in the release**: with the image goes `<file>-X.Y.Z-sources.tar`, Buildroot's legal-info of
  the same build: the source and patches of every open-source package in the image, their licences and a
  manifest (`manifest.csv`). That is what the GPL asks of whoever ships the binaries. Steps, after the
  build of the tag's commit:

  ```sh
  scripts/build-os.sh oem/ legal-info
  podman run --rm -v rs-br:/b:z -v "$PWD/out:/o" debian:trixie-slim cp -a /b/out/legal-info /b/out/images/rootfs.squashfs /o/
  scripts/release-image.sh out/rootfs.squashfs out/legal-info
  ```
- **Signature**: the release carries the image, `manifest.json` (name, version, build, file, size,
  SHA-256) and `manifest.json.sig`, an ML-DSA-65 signature of the manifest (post-quantum, FIPS 204;
  OpenSSL 3.5 or newer). `scripts/release-image.sh <rootfs.squashfs> <legal-info>` generates them from the image
  built at the tag's commit and attaches them to the release. The private key stays on the Mac, in
  `~/.config/rackside/release-key-ml-dsa-65.pem` (outside the repository; keep a copy in the password
  manager). The public one, `config/release-key.pub.pem`, goes in every image
  (`/usr/share/rm10/release-key.pub.pem`).
- **The signature does not lock**: the firmware is not official, so the device shows whether the image
  matches the project key and installs one that does not match after a warning and the person's
  confirmation. An image downloaded from the release that came signed and does not match is refused
  (corrupted download or swapped on the way); a file uploaded by hand without a signature installs with
  the warning.
- **Update from the web** (System page, Updates): the device checks the latest release of the `HOME_URL`
  repository once a day (can be turned off), downloads the image, checks it and installs it in the other
  copy, which boots once as a trial; or it receives a `.squashfs` uploaded through the page. While the
  repository is private, the check needs a GitHub token with content read access, saved on the same
  page.
- **Update from the front screen** (Device, then the System cell): the same engine, through the extras'
  screen socket (`/api/extras/update/screen/*`, no token or notes on that side). Install is held 2 s and
  does it all in one step: download, signature and SHA-256, install in the other copy, restart. An image
  that is not signed stops before installing and needs a second hold. While a newer release is known, the
  Menu's Device tile and Device's System cell show it in amber. The token is never typed on the screen.
- **Notifications**: the bell at the top of the KVM page (kvmd patch 0006) lists a new version, a version
  that did not boot and a clock that is not set. Dismissing a notice lasts until something else happens.

## Copies of what the build uses

The repository holds our code and patches; everything they apply to comes from upstream. So that a build
never depends on an upstream staying online, two copies are kept in private repositories of the
organization, and neither ever deletes anything:

- **Git mirrors** (`config/mirrors.txt`, `scripts/mirrors.sh`, weekly workflow `mirrors.yml` with the
  `MIRRORS_TOKEN` secret): the GL.iNet sources, and every upstream we patch or pin (kvmd, ustreamer,
  Janus, Rockchip MPP, aic8800, LVGL, Buildroot), with full history to rebase the patches on. A branch the
  source rewrites is kept under `preservado/<date>/`; a deleted one stays. Rockchip's kernel (3.9 GB) is
  over GitHub's push limit, so it is not mirrored here.
- **Sources archive** (`scripts/sources-archive.sh`, repository named in `SOURCES_REPO`): every file of
  Buildroot's download folder (each package's source, the pinned kernel tarball, the toolchain and the
  host tools), as assets of the release `dl` with a `SHA256SUMS`. `upload` after a build that downloaded
  something new; `restore` fills an empty build volume from it, so the build works offline.
