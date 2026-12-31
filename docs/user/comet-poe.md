---
title: Comet PoE (RM1PE)
description: Install Rackside OS on a GL.iNet Comet PoE through its recovery page, create the password with the reset button, and use a USB Wi-Fi adapter.
---

# Comet PoE (RM1PE)

Rackside OS also builds for the GL.iNet Comet PoE (GL-RM1PE). It has no front screen, so two things differ from
the Comet Pro: you install it through U-Boot's recovery page, and you prove you are at the device with the
reset button instead of a code.

> **Use only an RM1PE image.** Never put a Comet Pro (RM10) image on a Comet PoE, or the other way round. The
> wrong kernel can damage the HDMI input chip, and writing the firmware again may not repair it.

## What works

Tested on one Comet PoE: starting up, the setup page with the reset button, 1080p60 video, keyboard and mouse,
H.264 and H.265 in **Direct** and **WebRTC** modes, sound over WebRTC, the network cable, and a USB Wi-Fi adapter on 2.4 GHz.

If the picture lags, choose **Direct** as the video mode.

H.264 and H.265 are covered by patents. This project gives you its source code, and no patent licence.

## Make the image

There is no ready-made download. You need the RM1PE build from this repository and GL.iNet's own RM1PE firmware,
which the image is packed on. This was tested with
[GL.iNet's 1.10.3](https://fw.gl-inet.com/kvm/rm1pe/release/glkvm-RM1PE-1.10.3-1122-1795345153.img), SHA-256
`9e462a3d6356a367f906000e79698e0d75baf0c3641e4ff8b4d3173f1e4f0980`. Keep that file: it is also your way back.

1. Build: `BOARD=rm1pe scripts/build-os.sh`. The results are in `/b/out-rm1pe/images` of the build volume.
2. Copy `boot.img` and `rootfs.squashfs` out of it, then pack them (use `boot.img`, not `boot-dev.img`):

   ```sh
   python3 scripts/rkfw.py pack --base glkvm-RM1PE-1.10.3-1122-1795345153.img \
       --replace boot=boot.img --replace rootfs=rootfs.squashfs \
       --drop uboot --drop recovery --drop misc --drop oem --drop userdata \
       --out rackside-os-rm1pe-install.img
   ```

The `--drop` options leave the device's U-Boot and recovery as they are, so the recovery page still works
afterwards.

## Install with the recovery page

GL.iNet's normal upgrade page refuses this image ("Invalid firmware"), because GL.iNet did not sign it. Use the
recovery page:

1. Unplug the device. Connect its Ethernet port straight to a computer, and have a USB-C power supply ready: the
   computer does not power it through the cable.
2. Give the computer's Ethernet port the address `192.168.1.2`, mask `255.255.255.0`, gateway `192.168.1.1`. Turn
   off any VPN or proxy.
3. Hold the reset button while you plug in the power. Let go after the light has flashed blue 5 times. It then
   stays on.
4. Open `http://192.168.1.1`. Choose the image and press **Update firmware**. Do not use the options that update
   U-Boot itself.
5. Leave the power on for at least 5 minutes.
6. Set the computer's Ethernet back to automatic, and connect the device to your router or switch. It gets an
   address by itself: look for `rackside` in your router's list of devices.

A computer left on `192.168.1.2` may lose its connection when you plug it back into your own network, so do step 6
before you do.

To install a newer image later, use **Install from a file** on the **System** page: the page shows a number, and you
press the reset button that many times, twice over. Or do the steps above again.

## Create the password with the reset button

The setup page asks for the code on the front screen. This device has none, so use the button:

1. Open `https://<address>`. The browser warns about the certificate, which the device made itself: continue.
2. Press the reset button **3 times quickly** (each press shorter than a second).
3. Wait about 10 seconds. The code box changes to an **Ask for a number** button. If it does not, reload the page.
4. Press **Ask for a number**, then press the reset button as many times as the page shows, about once a second.
5. The page may show a second number. Do the same again.
6. Set the password. The user is `admin`.

You have 10 minutes from the 3 presses. If they run out, start again from step 2.

> **Do not hold the button for 10 seconds.** That is a factory reset.

The same 3 presses also work later, if you lose the password: they clear the web password, so the page asks for a
new one ([Recovery](recovery.md)).

## USB Wi-Fi

Plug a supported adapter into the device, open **Network** on the web page and pick your network. Keep the cable
connected until Wi-Fi works.

The image has one Wi-Fi driver, `rtw88`, for USB adapters with the Realtek **RTL8812BU** or **RTL8822BU** chip.
Only the ASUS `0b05:184c` has been tested. The driver also recognises these, not tested here:

| Brand | Adapters (USB ID) |
|---|---|
| ASUS | USB-AC55 B1 (`0b05:1841`), USB-AC58 A1 (`0b05:19aa`), `0b05:1870`, `0b05:1874` |
| Buffalo | WI-U2-866DM (`0411:03d1`), WI-U3-866DHP (`0411:03d0`) |
| D-Link | DWA-181 (`2001:331e`), DWA-182 D1 (`2001:331c`), DWA-183 D (`2001:331f`), DWA-T185 A1 (`2001:3322`) |
| Edimax | EW-7822ULC (`7392:b822`), EW-7822UTC (`7392:c822`), EW-7822UAD (`7392:f822`), `7392:d822`, `7392:e822` |
| ELECOM | WDB-867DU3S (`056e:4011`) |
| Hawking | HW12ACU (`0e66:0025`) |
| Linksys | WUSB6400M (`13b1:0043`), WUSB3600 v2 (`13b1:0045`) |
| LiteOn | `04ca:8602` |
| Mercusys | MA30H (`2c4e:0107`), MA30N (`2c4e:010a`) |
| Netgear | A6150 (`0846:9055`) |
| Realtek | `0bda:b812`, `0bda:b81a`, `0bda:b82c`, `0bda:2102` |
| TP-Link | Archer T3U v1 (`2357:012d`), Archer T3U Plus v1 (`2357:0138`), Archer T4U v3 (`2357:0115`), `2357:0116`, `2357:0117`, `2357:012e` |
| TRENDnet | TEW-805UBH (`20f4:805a`), TEW-808UBM (`20f4:808a`) |

Makers change the chip between versions of the same model, so check the USB ID and not only the name. Other chips
do not work, even though the image holds firmware files for some of them: their drivers are not built.

## Put a wired device on the Wi-Fi's network

On **Network**, join a Wi-Fi network, then **Turn on** under **Bridge Wi-Fi to the cable**. Plug the other device
(a Raspberry Pi, for example) into the Ethernet port. Power the Comet by USB-C: that port no longer goes to a PoE
switch. Do not plug a network that has its own router into it: it is meant for a device
([Settings](settings.md#network) has the details).

### When the bridge turns off

The bridge is off until you turn it on, and the choice is saved.

| What happens | Bridge | Your saved choice |
|---|---|---|
| The USB Wi-Fi adapter is missing at start | Off | Turned off after about 30 seconds |
| The Wi-Fi is off or cannot connect at start | Off | Turned off after 5 minutes |
| The Wi-Fi is turned off or lost later | Off after about 20 seconds | Kept: the bridge starts again when the Wi-Fi is back |
| The USB Wi-Fi adapter is unplugged later | Off | Kept: the bridge starts again when the adapter is back and connected |
| You press the reset button 5 times quickly, or use the button on the page | Off | Turned off |

Once the choice is turned off, the bridge stays off until you turn it on again. While the web page waits for reset
button presses, 5 presses answer the page and do not turn the bridge off.

Bridging was tested on one device. The rules in this table were tested in a simulated network, not yet on a device.

## Add an SSH key

1. On **Privacy and ports**, paste your public key in **SSH** and press **Add key**.
2. The page shows a number. Press the reset button that many times, about once a second, then wait.
3. The page shows a second number. Do the same again. The key is added.
4. Turn SSH on, then log in as `root`.

You have 5 minutes. If you press another number of times, no key is added: wait half a minute and ask again.
Short presses only: holding the button for 10 seconds erases your settings. More in
[Privacy](privacy.md#ssh-keys).

## Serial console and virtual media

The Comet Pro changes these two on its front screen. Here they are switches on **Privacy and ports**: click one, then
press the reset button as many times as the page shows, twice over. The change restarts the KVM service, so you may
have to log in again. The serial console needs a root password first (turn SSH on, log in and run `passwd`).

## What does not work yet

- **Downloading updates from the web page.** The releases are for the Comet Pro, so the System page does not
  offer them here, and the device refuses to install an image made for another device. An image you built yourself
  installs from a file: the page shows a number, and you press the reset button that many times, twice over.

## Back to GL.iNet's firmware

Follow "Install with the recovery page" with GL.iNet's own file. This was not tested after installing Rackside OS.
GL.iNet describes the same steps in
[How to unbrick KVM via U-Boot](https://docs.gl-inet.com/kvm/en/faq/how_to_unbrick_kvm_via_u-boot/). It may erase
your settings.
