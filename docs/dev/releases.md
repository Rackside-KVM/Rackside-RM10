# Versions and releases

- **Commits** follow [Conventional Commits](https://www.conventionalcommits.org/): `feat(screen): ...`,
  `fix(extras): ...`, `docs: ...`, `ci: ...`. Scopes used: `screen`, `extras`, `web`, `boot`, `system`,
  `build`. A change that breaks something takes `!` (`feat(boot)!: ...`) or `BREAKING CHANGE:` in the
  body.
- **CI** (`.github/workflows/ci.yml`): on every push to `main` and on PRs, the extras tests (Python) and
  the front screen unit tests. The image (Buildroot, 1 to 3 hours) builds for each release in the Image
  workflow, below; for development it builds locally with `scripts/build-os.sh`.
- **Release** (`.github/workflows/release.yml`): after green CI on `main`, semantic-release reads the
  commits since the last tag. `feat` bumps the minor, `fix` and `perf` the patch, a breaking change the
  major (in the 0.x series, `feat` bumps the minor). It creates the tag `vX.Y.Z` and the GitHub release
  with the notes, as a draft: the Image workflow publishes it once the signed image is on it, so no
  release is ever public without one (and marks it latest only when no newer release is out). Once it is
  published, the Image workflow's `comment` job (`scripts/release-comments.sh`) links it on each pull
  request it carries and on each issue those pull requests close; semantic-release itself comments on
  nothing, as it would link a draft. A release carries every commit since the newest published release
  before it, so the changes of a draft whose image failed come with the next one. Only a run that
  publishes the release comments: building an already published tag again by hand does not. Releases
  published out of order can give a pull request two comments, one per release. If `comment` fails,
  "Re-run failed jobs" posts only the missing comments (a new run of the whole workflow would skip them,
  as the release is published by then). Commits that are only `docs`, `ci`, `test`, `chore` and `refactor`
  do not produce a release. The tools it runs are pinned by `.github/release/package-lock.json` (installed
  with `npm ci --ignore-scripts`). To update them, change the versions in `.github/release/package.json`,
  run `npm install --package-lock-only --ignore-scripts` in `.github/release`, and commit both files.
- **Version in the image**: `scripts/build-os.sh` reads `git describe`. On the tag's commit,
  `VERSION_ID=X.Y.Z` in os-release; N commits after it, `X.Y.(Z+1)-dev.N`, a pre-release of the next
  patch, so it sorts after the tag (as `X.Y.Z-dev.N` it would sort before, and the updater would offer the
  older tag as newer). `BUILD_ID` stays the commit (with `+` if
  there was an uncommitted change). The front screen (Device) and the System page show both.
- **Image in the release** (`.github/workflows/image.yml`): when Release makes a tag, the Image workflow
  builds the image from that tag on an arm64 runner (`scripts/build-os.sh all legal-info`), signs it and
  attaches it to the release with `scripts/release-image.sh`. It is a complete system built only from
  public sources and this repository; nothing in it comes from the vendor image. Four jobs (and `comment`,
  above): `tag` finds the tag and the commit it points at (on `main`), and each job that builds or signs
  checks out that commit, never the tag name; `build` has no secrets and a read-only token, since it
  runs the build scripts of every package; `prepare` (no secret, not in the environment `release`)
  refuses links and special files in the build's output, reads the image and the sources
  (`release-image.sh --no-sign`: unsquashfs, the dev-image checks, the sources archive) and uploads the finished files as the artifact `release`; `sign`, in the
  environment `release` that only `main` can use, holds the key. A crafted image can run code only in
  `build` and `prepare`, where there is no key to read. `sign` runs no tool on the image. First it checks
  the tag still points at the commit, then `scripts/verify-release.py` (in steps with no secret in their
  environment; the job's secrets still reach its runner, so what runs there is kept to the artifact
  download and Python's `json` and `hashlib`): the
  folder holds exactly the four files, all plain; the manifest has the expected keys and file names, the
  tag's version and a build that starts the tag's commit; the size and SHA-256 of the image and of the boot
  image, recomputed there, are those in the manifest. Only then does the step that has the key write it to
  a private file, sign `manifest.json` (`--sign`), and delete the file; the token that uploads comes in a
  later step. What this does not give: `sign` signs what `build` made, so it does not prove the build is
  honest (the reproducible build is how anyone checks that), and the sources archive is not in the
  manifest, so its content is not covered by the signature. The `apt` packages of `sign` (openssl, gh,
  python3, git) are not pinned to versions, because Debian drops old ones from its mirror; the container
  is pinned by digest. Every log of the workflow is public and none prints the key or a token. The jobs run
  the scripts of the release's own commit, so a tag made before this flow (before `scripts/verify-release.py`
  existed) cannot be released by it.
  One Actions cache makes the next build faster and changes nothing in the image: the downloads (each file
  is checked against its hash); it starts over when `scripts/build-os.sh` changes (Buildroot version or
  container). There is no compiler cache in the workflow: the build job is untrusted, and a cache it saved
  would be trusted by the next release, so each release compiles from clean (`BR2_CCACHE` still speeds up
  local builds).
  Run by hand (Actions, Image, Run workflow) with a tag and `upload` off, it only builds: the build is
  reproducible, so its SHA-256 must match the one in that release's manifest.
- **Sources in the release**: with the image goes `<file>-X.Y.Z-sources.tar`, Buildroot's legal-info of
  the same build: the source and patches of every open-source package in the image (and gcc's, whose
  runtime libraries are in it), their licences and a manifest (`manifest.csv`), plus this repository at
  the tag (`<file>-X.Y.Z-repository.tar.gz`: the kernel config, the board files and everything else the
  build reads). That is what the GPL asks of whoever ships the binaries. The Image workflow does this;
  by hand, after the build of the tag's commit:

  Always in `/b/out`, the folder CI uses: Buildroot reproduces an image only with the same output path,
  which ends up in several files (`OUT_DIR` is for comparing builds, never for a release).

  ```sh
  scripts/build-os.sh all legal-info
  podman run --rm -v rs-br:/b:z -v "$PWD/out:/o" debian:trixie-slim cp -a /b/out/legal-info /b/out/images/rootfs.squashfs /b/out/images/boot.img /o/
  scripts/release-image.sh out/rootfs.squashfs out/boot.img out/legal-info
  ```
- **Installer**: owners install from GL.iNet's firmware over SSH ([docs/user/install.md](../user/install.md))
  with `install.sh`, which the website publishes from `scripts/installer/make.sh` (the template
  `install-from-stock.sh.in` filled with `config/brand.env` and the release key). It needs the release's
  `<file>-X.Y.Z-boot.img` and the signed manifest that names it. No release carries a vendor-format
  install file: that file needs the vendor's loader, whose SPL is a GL.iNet build of GPL U-Boot without
  published source, so the project cannot redistribute it. `scripts/install-image.sh` stays for building
  one for your own device from your own copy of the vendor firmware.
  **Order**: publish `install.sh` to the website only after a release that carries
  `rm10-erase-stock-settings.service` is out. The installer takes the newest release, and with an older one
  an `erase` answer does nothing until an update. An older installer with a newer release is harmless.
- **Signature**: the release carries the image, the boot image, `manifest.json` (name, version, build,
  file, size, SHA-256, and `boot`: file, size, SHA-256) and `manifest.json.sig`, an ML-DSA-65 signature of
  the manifest (post-quantum, FIPS 204; OpenSSL 3.5 or newer).
  `scripts/release-image.sh <rootfs.squashfs> <boot.img> <legal-info>` generates them from the image
  built at the tag's commit and attaches them to the release. The private key lives in the GitHub
  environment `release` as `RELEASE_KEY_B64` (the PEM file in base64, one line), which only the Image
  workflow's signing job on `main` can read; the maintainer keeps the original outside the repository
  (by default `~/.config/rackside/release-key-ml-dsa-65.pem`) for signing by hand. The public one, `config/release-key.pub.pem`, goes in every image
  (`/usr/share/rm10/release-key.pub.pem`).
- **The signature does not lock**: the firmware is not official, so the device shows whether the image
  matches the project key and installs one that does not match after a warning and the person's
  confirmation. An image downloaded from the release that came signed and does not match is refused
  (corrupted download or swapped on the way); a file uploaded by hand without a signature installs with
  the warning.
- **Update from the web** (System page, Updates): the device checks the newest release of the `HOME_URL`
  repository that carries an image (releases with notes only are skipped) once a day (can be turned off), downloads the image, checks it and installs it in the other
  copy, which boots once as a trial; or it receives a `.squashfs` uploaded through the page. Releases from a
  private repository (a private fork, for example) need a GitHub token with content read access, saved
  on the same page.
- **Update from the front screen** (Device, then the System cell): the same engine, through the extras'
  screen socket (`/api/extras/update/screen/*`, no token or notes on that side). Install is held 2 s and
  does it all in one step: download, signature and SHA-256, install in the other copy, restart. An image
  that is not signed stops before installing and needs a second hold (that hold is the yes; the screen then reads
  the install's code itself and goes on). While a newer release is known, the
  Menu's Device tile and Device's System cell show it in amber. The token is never typed on the screen.
- **Notifications**: the bell at the top of the KVM page (kvmd patch 0006) lists a new version, a version
  that did not boot and a clock that is not set. Dismissing a notice lasts until something else happens.
