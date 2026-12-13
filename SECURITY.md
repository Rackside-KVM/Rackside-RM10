# Security

## Release signatures

Each release carries:

| File | Contents |
| :--- | :--- |
| `<name>-X.Y.Z.squashfs` | The system image, which also carries its own boot image (`/usr/share/rm10/boot.img`, the same file as below) |
| `<name>-X.Y.Z-boot.img` | The boot partition of the same build (kernel, device tree, the start of the system), which the installer writes |
| `manifest.json` | Name, version, build (commit), image file name, size and SHA-256, and the boot image's name, size and SHA-256 |
| `manifest.json.sig` | ML-DSA-65 signature of `manifest.json` (post-quantum, NIST FIPS 204) |
| `<name>-X.Y.Z-sources.tar` | Source, patches and licences of every open-source package in the image (Buildroot legal-info), and this repository at the tag (not signed: not in the manifest) |

The device verifies the signature with the project's public key, built into every image at
`/usr/share/rm10/release-key.pub.pem` (from [config/release-key.pub.pem](config/release-key.pub.pem)),
then checks the image's size and SHA-256 against the manifest. To check a release yourself (OpenSSL 3.5
or newer):

```sh
openssl pkeyutl -verify -pubin -inkey config/release-key.pub.pem -rawin \
    -in manifest.json -sigfile manifest.json.sig
shasum -a 256 <name>-X.Y.Z.squashfs     # must match "sha256" in manifest.json
```

The private key is never in the repository. Releases are built and signed by GitHub Actions
([image.yml](.github/workflows/image.yml)) in separate jobs: the image builds in a job with no secrets, a
second job with no secrets reads the build's output and prepares the release files, and only a separate
signing job, in a protected environment that only the `main` branch can use, reads the key. The signing
job runs no tool on the image: it checks that the files are plain, that their size and SHA-256 are those in
the manifest and that the manifest is for the tag, and only then writes the key to a private temporary
file, signs `manifest.json`, and deletes the file before the release files are uploaded; no log prints it.
The signature says that the files are those the build job made; because the build is reproducible, anyone
can build a release's tag and compare the SHA-256 with its manifest. The sources archive is not in the
manifest and is not covered by the signature.

**What the signature protects.** The device installs an update through `rm10-extras`, the service behind
the web pages and the front screen, and a root helper (`sys-apply install-update`) moves the image into the
other slot. Root copies the staged image itself and checks the signature, the version and the access policy,
so a web login cannot install anything but a signed update: an image that is not signed (or that is lower in
access policy) installs only with a one-time code that root shows on the device's front screen and the
person at the device types on the web page. Whoever controls the `rm10-extras` process itself is out of that
protection (it can ask root for anything its helpers allow and relay what is typed): treat that process as
close to root. A compromised `rm10-extras` can also swap the staged image at the moment the person at the screen holds Install on
an image that is not signed (the screen then reads the code of the request root made for the swapped image). The
limits are in [docs/dev/system.md](docs/dev/system.md#threat-model-and-known-limits).

**Signatures are for trust, not lock-in.** An image that is not signed by the project key still installs,
after a warning and the owner's confirmation at the device (the code on its front screen). A download from a signed release that does not verify is
refused, since it was damaged or altered on the way.

## What the device exposes

- The web interface (HTTPS) behind PiKVM's login, with optional two-factor codes. The extras pages are
  behind the same login; a change must come from the device's own pages (JSON body, same origin).
- The setup by phone opens the device's own Wi-Fi only while the front screen shows it, with a new password
  each time, shown on the screen as a QR code. Its page and API need no web login, so nginx answers them
  only to addresses of that Wi-Fi's own network (10.42.0.0/24). A host on the wired LAN that routes to
  10.42.0.1 is refused, and one that fakes a 10.42.0.x source never sees the answers, so it cannot finish a
  TCP connection. The API also answers only requests made to the name 10.42.0.1, so a page of another site
  open on the phone cannot use it through the Wi-Fi's DNS, which gives every name the device's address. The device has no firewall, so that address check is the barrier: keep the window short
  and do not run it on a network you do not trust.
- SSH is off by default and takes keys only, never a password. Keys are added on the Privacy page (behind
  the web login); it is switched on there or from the front screen behind its PIN, and a factory reset
  turns it off and erases the keys.
- The serial console over the KVM's USB cable is off by default. It is turned on from the Privacy page
  (behind the web login) or from the front screen, where the switch works only behind a PIN
  ([docs/dev/serial-console.md](docs/dev/serial-console.md)).
- Nothing connects to a vendor cloud. The only outgoing connections the OS makes by itself are NTP and,
  when turned on, the daily release check on GitHub. With kvmd's defaults, as on PiKVM, `kvmd-janus` also
  asks Google's STUN server (`stun.l.google.com:19302`) for the public address when it starts and then
  every 10 seconds, from boot, so WebRTC video can pass through NAT; the browser that opens the video is
  given the same server.

## Reporting a vulnerability

Please report privately through GitHub: the repository's **Security** tab, **Report a vulnerability**.
Do not open a public issue for a vulnerability.
