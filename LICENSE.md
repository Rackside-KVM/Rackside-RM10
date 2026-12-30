# Licence

This repository holds code under more than one licence. Each file's licence is listed in
[REUSE.toml](REUSE.toml); the texts are in [LICENSES](LICENSES).

| What | Licence |
| :--- | :--- |
| Our own code and documents: `src/`, `scripts/`, `config/`, `docs/`, `transition/`, `research/`, the board files in `os/board/` | [PolyForm Shield 1.0.0](LICENSES/LicenseRef-PolyForm-Shield-1.0.0.md) |
| Changes to the Linux kernel and its drivers: `patches/kernel`, `patches/linux`, `patches/aic8800`, `patches/rtw88` | [GPL-2.0-only](LICENSES/GPL-2.0-only.txt), as the kernel |
| Changes to PiKVM (`patches/kvmd`, `patches/ustreamer`) and our kvmd configuration files | [GPL-3.0-or-later](LICENSES/GPL-3.0-or-later.txt), as PiKVM |
| Changes to Janus (`patches/janus-gateway`) | [GPL-3.0-only](LICENSES/GPL-3.0-only.txt), as Janus |
| Changes to yarl and propcache (`patches/python-yarl`, `patches/python-propcache`) | [Apache-2.0](LICENSES/Apache-2.0.txt), as those projects |
| Buildroot packages and configuration (`os/package/**/*.mk`, `Config.in`, `*.hash`, `os/configs`), and `patches/buildroot` | [GPL-2.0-or-later](LICENSES/GPL-2.0-or-later.txt), as Buildroot |

## What PolyForm Shield means here

Source-available, not open source. You may use Rackside OS for any purpose, at home or in a company
(running it on your own KVMs is fine), read it, change it and share it under the same terms. You may not
use it to provide a product or service that competes with it: selling the firmware or images of it,
shipping it in a device you sell, or offering it as a service. Free competing products count too. The
licence text decides; this summary does not replace it.

The system image also contains third-party programs under their own licences (PiKVM, Linux, Buildroot
packages, LVGL and others) and closed vendor files from the OEM layer; see [SECURITY.md](SECURITY.md)
and [docs/dev/releases.md](docs/dev/releases.md) for what a release carries.

Required Notice: Copyright 2026 the Rackside OS authors (https://github.com/Rackside-KVM/Rackside-RM10)
