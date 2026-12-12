# Contributing

## Layout

| Folder | What is in it |
| :--- | :--- |
| `os/` | Buildroot external tree: `board/rm10` (overlays, post-build and post-image scripts, boot), `configs/rm10_defconfig`, `package/` (our packages and the PiKVM ones) |
| `src/rm10-screen/` | Front screen app (C, LVGL 9), with a desktop simulator and unit tests |
| `src/rm10-extras/` | Extras service (Python, aiohttp), its root helpers and web pages |
| `src/lt86102d/` | HDMI splitter controller (C) |
| `patches/` | Changes to upstream projects; each folder is applied by the build ([patches/README.md](patches/README.md)) |
| `config/` | `brand.env` (the only place with the product name), `base.env` (the vendor image), `oem.txt`, `release-key.pub.pem` |
| `scripts/` | `build-os.sh`, `release-image.sh`, `installer/` (`install.sh` from the vendor firmware), `install-image.sh`, `rkfw.py` (Rockchip image tool), `extract-oem.sh` (for the transition image and research only) |
| `transition/` | Phase 1 image: the vendor firmware without the cloud (`transition/build.sh`) |
| `research/` | Records of experiments on the device; not part of the build |
| `docs/user/`, `docs/dev/` | Owner guides and engineering notes |

## Building

Needs `podman`. Nothing comes from the vendor image.

```sh
scripts/build-os.sh                               # Buildroot in an arm64 container
DEV=1 scripts/build-os.sh                         # the development image (overlay-dev); never released
```

Buildroot, the download cache and the output live in the podman volume `rs-br`. The image is
`/b/out/images/rootfs.squashfs` in that volume, next to `boot.img` and `boot-dev.img`. A first build
takes one to two hours; later ones rebuild only what changed (`scripts/build-os.sh <package>-dirclean all`
forces one package).

The version in the image comes from `git describe`: `X.Y.Z` on a release tag, `X.Y.Z-dev.N` after it,
and the build is the commit (with `+` when the tree had uncommitted changes).

## Tests

```sh
(cd src/rm10-extras && python3 -B -m unittest discover -s test)
(cd src/rm10-screen && make test BUILD=/tmp/screen-build)
```

CI runs the same on every push and pull request. The Buildroot build also runs the extras and
`lt86102d` tests before packaging. Tests that need the device in hand are listed in
[docs/dev/device-tests.md](docs/dev/device-tests.md).

The front screen has a simulator that renders each screen to a PNG: see `src/rm10-screen/Makefile`
(`make sim`).

## Guides

The owner guides in `docs/user` are also the website's docs (rackside-kvm.github.io/docs), with a Markdown
copy of each page and `llms.txt` for AI assistants. The site's `docs.py` renders them; nothing else feeds
the site's guides.

- Each guide starts with a `title` and a `description` (one sentence: the description is what
  `llms.txt` shows). The menu is the lists of links in `README.md`, by group.
- Portuguese lives in `docs/user/pt`, with the same file names. Change both languages in the same commit.
- Plain words for people who are not technical. Buttons in bold, spelled as the screen or page shows
  them: in Portuguese, the front screen's label from `src/rm10-screen/src/i18n.c`. The web pages (ours and
  kvmd's) are English only, so a Portuguese guide names their controls by the English label on the page.
- Pictures of the front screen come from the simulator (`make sim`), in both languages, in
  `docs/user/images`.

## Commits and releases

Commits follow [Conventional Commits](https://www.conventionalcommits.org/), with the scopes `screen`,
`extras`, `web`, `boot`, `system` and `build`. After CI passes on `main`, semantic-release tags the
version and writes the release notes. The image is built from the tag and attached with
`scripts/release-image.sh`, which signs it. Details in [docs/dev/releases.md](docs/dev/releases.md).

## Licence of contributions

Our own code is under PolyForm Shield 1.0.0 and the patches keep their upstream licences
([LICENSE.md](LICENSE.md)). New top-level folders or files with a different licence need an entry in
[REUSE.toml](REUSE.toml).

- **Patches to upstream projects** (`patches/`, and the files [REUSE.toml](REUSE.toml) marks with an
  upstream licence) are accepted under that licence only.
- **Our own code**: you keep the copyright of what you contribute, and you grant the project's
  maintainers (the Rackside-KVM organisation on GitHub) a perpetual, worldwide, non-exclusive, free,
  irrevocable licence to use, change and distribute your contribution and to license it to others under
  any terms, including the project's licence at the time and any later one. This lets the project change
  its licence, or offer the code under other terms, without asking every contributor again.
- Sign off each commit (`git commit -s`, the [Developer Certificate of Origin](https://developercertificate.org/))
  to confirm that you wrote the change or may contribute it on these terms.

## Rules the code keeps

- The product name lives only in `config/brand.env`: packages, files, settings keys and identifiers use
  neutral names (`rm10-*`), so renaming the project changes one file.
- No vendor binary goes into the repository; the build takes them from the vendor image each person
  downloads (`config/oem.txt`).
- The bootloader and the vendor's recovery mode are never modified.
- A signature never locks the owner out: unsigned images install after a warning.
