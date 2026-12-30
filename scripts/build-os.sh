#!/bin/sh
# Builds the OS with Buildroot, in an arm64 container.
# Usage: [DEV=1] [BOARD=rm1pe] scripts/build-os.sh [make targets]
#   BOARD=rm1pe   the Comet PoE (os/configs/rm1pe_defconfig) in place of the Comet Pro. Builds in /b/out-rm1pe.
#   Nothing from the vendor image: every source is public (see legal-info) or in this repository.
#   DEV=1         the development image: adds os/board/rm10/overlay-dev (root shell on the USB serial
#                 port with no password, SSH keys kept by a factory reset, journal saved at shutdown).
#                 os-release says VARIANT_ID=dev, and scripts/release-image.sh refuses it.
#   The output folder remembers the variant it was built as (.rs-variant: dev or release). Buildroot never
#   removes a file an overlay put in target/ (its manual says a full "make clean all" is needed for that), so
#   when the variant changes the target is cleaned first: target/ and the stamps that say it was installed
#   (a target-only clean, checked against Buildroot's package/pkg-generic.mk), keeping the rest of the build.
# Buildroot, downloads and output live in the podman volume rs-br (/b/buildroot, /b/dl, /b/out).
# Our own packages (os/package, built from this repository) are built again from a fresh copy every time.
# Buildroot gets the patches in patches/buildroot before it builds.
# OUT_DIR=/b/<folder> builds in another folder of the volume (to compare two builds from scratch). Never for a
#   release: the output path ends up in the image, and releases are built in /b/out, like in CI.
# The image is /b/out/images/rootfs.squashfs; scripts/release-image.sh signs and publishes it.
set -eu

# A Buildroot bump changes both lines: the tag, and the commit it points to (git ls-remote ... refs/tags/<tag>^{}).
# A tag can be moved; the commit cannot.
BUILDROOT_VERSION=2026.02.3
BUILDROOT_COMMIT=679b9ead7620bbf193620d1ebf56f53c1764d37a
# debian:trixie-slim, pinned by the digest of the multi-architecture index.
CONTAINER="docker.io/library/debian@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0"
PACKAGES="build-essential file wget cpio unzip rsync bc python3 git ca-certificates perl"

repo=$(cd "$(dirname "$0")/.." && pwd)
targets=${*:-all}
variant=${DEV:+dev}
variant=${variant:-release}
board=${BOARD:-rm10}
case $board in
rm10) out=/b/out ;;
rm1pe) out=/b/out-rm1pe ;;
*) echo "BOARD must be rm10 or rm1pe: $board" >&2; exit 1 ;;
esac
out=${OUT_DIR:-$out}
# It goes into the container's shell unquoted, and under an rm -rf: only plain names inside the volume.
case $out in
/b/*[!A-Za-z0-9._/-]* | */../* | */.. | */. | */./* | *//*) echo "OUT_DIR must be a plain folder inside /b: $out" >&2; exit 1 ;;
/b/?*) ;;
*) echo "OUT_DIR must be a plain folder inside /b: $out" >&2; exit 1 ;;
esac
# The build in os-release: the repository's commit, with "+" when there were uncommitted changes.
build=$(git -C "$repo" rev-parse --short HEAD)
[ -z "$(git -C "$repo" status --porcelain)" ] || build="$build+"
# Version: the release tag (v1.2.3 becomes 1.2.3) on the tag's commit; N commits after it, 1.2.4-dev.N, a
# pre-release of the next patch, so it sorts after 1.2.3 (1.2.3-dev.N would sort before it, and the updater
# would offer 1.2.3 as newer). With no tag at all, 0.0.0-dev.
version=$(git -C "$repo" describe --tags --match 'v[0-9]*' 2>/dev/null || true)
case $version in
"") version=0.0.0-dev ;;
*-*-g*) version=$(echo "$version" | awk -F- '{ split(substr($1, 2), v, "."); printf "%d.%d.%d-dev.%d", v[1], v[2], v[3] + 1, $(NF - 1) }') ;;
*) version=${version#v} ;;
esac

exec podman run --rm --arch arm64 \
    -v rs-br:/b:z \
    -v "$repo:/repo:ro" \
    -e BR2_DL_DIR=/b/dl \
    -e FORCE_UNSAFE_CONFIGURE=1 \
    -e OS_BUILD="$build" \
    -e OS_VERSION="$version" \
    -e OS_VARIANT="${DEV:+dev}" \
    "$CONTAINER" \
    bash -c "set -e
        apt-get -qq update && apt-get -qq install -y --no-install-recommends $PACKAGES >/dev/null
        [ -d /b/buildroot ] || git clone -q --depth 1 -b $BUILDROOT_VERSION https://gitlab.com/buildroot.org/buildroot.git /b/buildroot
        cd /b/buildroot
        [ \"\$(git describe --tags)\" = $BUILDROOT_VERSION ] || { echo 'Buildroot is not at $BUILDROOT_VERSION: remove /b/buildroot from the rs-br volume and build again' >&2; exit 1; }
        [ \"\$(git rev-parse HEAD)\" = $BUILDROOT_COMMIT ] || { echo 'Buildroot is not at commit $BUILDROOT_COMMIT (remove /b/buildroot from the rs-br volume and build again)' >&2; exit 1; }
        # Our fixes to Buildroot itself (patches/buildroot), applied on the clean version at every build.
        git checkout -q -- .
        for p in /repo/patches/buildroot/*.patch; do git apply \"\$p\"; done
        # Always from the repository's defconfig. A change to it reaches the configuration of a package that is
        # already built only through the clean below (busybox's settings): Buildroot does not redo it by itself.
        make -s O=$out BR2_EXTERNAL=/repo/os ${board}_defconfig
        # Buildroot does not track overlay files: one that was copied into target/ stays after the overlay
        # stops listing it, and the image would keep it (the root autologin of a DEV build, in a release).
        # So when the variant changes (or is not known), target/ goes, and so do the stamps that say it was
        # installed (the target-installed stamp of each package, one level down in build/), and the packages
        # install into it again from their build folders.
        if [ \"\$(cat $out/.rs-variant 2>/dev/null || true)\" != $variant ] && [ -d $out/build ]; then
            echo 'build variant changed (or unknown): cleaning the target' >&2
            rm -rf $out/target
            find $out/build -mindepth 2 -maxdepth 2 -name .stamp_target_installed -delete
        fi
        echo $variant > $out/.rs-variant
        if [ \"${DEV:-}\" ]; then
            sed -i 's#^BR2_ROOTFS_OVERLAY=\"\\(.*\\)\"\$#BR2_ROOTFS_OVERLAY=\"\\1 \$(BR2_EXTERNAL_RM10_PATH)/board/rm10/overlay-dev\"#' $out/.config
            grep -q 'board/rm10/overlay-dev\"\$' $out/.config || { echo 'could not add overlay-dev' >&2; exit 1; }
            make -s O=$out olddefconfig
        fi
        # busybox's .config is made from the fragment and the defconfig's password method when it is first
        # configured, so when either changes the package is cleaned and built again.
        sum=\$({ cat /repo/os/board/rm10/busybox.fragment; grep '^BR2_TARGET_GENERIC_PASSWD' $out/.config; } | sha256sum)
        [ \"\$(cat $out/.busybox-config-sum 2>/dev/null)\" = \"\$sum\" ] || make -s O=$out busybox-dirclean
        echo \"\$sum\" > $out/.busybox-config-sum
        # systemd takes libseccomp (the filters in the units' settings) only when it is configured: adding the
        # package to the defconfig does not make Buildroot build systemd again, so it is cleaned when that changes.
        seccomp=\$(grep '^BR2_PACKAGE_LIBSECCOMP=' $out/.config || echo off)
        [ \"\$(cat $out/.systemd-seccomp 2>/dev/null)\" = \"\$seccomp\" ] || make -s O=$out systemd-dirclean
        echo \"\$seccomp\" > $out/.systemd-seccomp
        # The kernel is configured and patched once, when it is first built: a change to its options
        # (patches/kernel/rm10.config), its patches or the defconfig's kernel lines would leave the old kernel
        # in the image. So when any of them changes the kernel is cleaned and built again, and with it every
        # enabled package that builds kernel modules (Buildroot does not build them again for a new kernel: a
        # module built for the old options reads the new kernel's structures at the wrong offsets).
        # The kernel headers the toolchain was built with come from the same source and patches: a changed patch
        # to include/uapi would leave programs compiled against the old ones, and only a clean output folder
        # (host/ and staging/ live in it) builds the toolchain again. So that one case stops the build. The sum
        # covers only the patches that touch include/uapi and the kernel's source and header settings, so other
        # kernel changes never stop it.
        uapi=\$({ grep -l '^+++ [^ ]*/include/uapi' /repo/patches/kernel/*.patch /repo/patches/linux/*.patch 2>/dev/null | xargs -r cat; grep -E '^BR2_LINUX_KERNEL_CUSTOM_|^BR2_KERNEL_HEADERS' $out/.config; } | sha256sum)
        if [ -f $out/.linux-uapi-sum2 ] && [ \"\$(cat $out/.linux-uapi-sum2)\" != \"\$uapi\" ]; then
            echo 'a kernel patch to include/uapi changed: delete the output folder $out in the rs-br volume and build again' >&2
            exit 1
        fi
        echo \"\$uapi\" > $out/.linux-uapi-sum2
        # The whole Buildroot .config is in the sum, not only its kernel lines: packages turn kernel options on
        # by themselves (audit, nftables, systemd's oomd...), and so do a few other settings. Only the overlay
        # line is left out, so switching between DEV=1 and a release does not build the kernel again.
        sum=\$({ cat /repo/patches/kernel/* /repo/patches/linux/*; grep -v '^BR2_ROOTFS_OVERLAY=' $out/.config; } | sha256sum)
        if [ \"\$(cat $out/.linux-config-sum 2>/dev/null)\" != \"\$sum\" ]; then
            make -s O=$out linux-dirclean
            # modules_install only clears the folder of the version it installs: a new kernel version would
            # leave the old modules in the image. Every module package is built again just below.
            rm -rf $out/target/lib/modules
            for mk in /repo/os/package/*/*.mk package/*/*.mk; do
                grep -q '(kernel-module)' \"\$mk\" || continue
                pkg=\$(basename \"\$mk\" .mk)
                grep -q \"^BR2_PACKAGE_\$(echo \"\$pkg\" | tr a-z- A-Z_)=y\" $out/.config || continue
                echo \"kernel changed: building \$pkg again\"
                make -s O=$out \"\$pkg-dirclean\"
            done
        fi
        echo \"\$sum\" > $out/.linux-config-sum
        # The same for every other package with a folder in patches/ (BR2_GLOBAL_PATCH_DIR): Buildroot patches
        # a package once, when it extracts it, so a new or changed patch would never reach a package that was
        # already built (ustreamer once kept running without its new option). A change cleans that package.
        # patches/kernel and patches/linux are the kernel's (above); patches/buildroot is Buildroot's own.
        for dir in /repo/patches/*/; do
            pkg=\$(basename \"\$dir\")
            case \$pkg in kernel | linux | buildroot) continue ;; esac
            # Every patch and hash under the folder, a version subfolder (<folder>/<version>/, which Buildroot
            # takes in place of the folder) included; other files (patches/ustreamer/test) are not applied.
            sum=\$(find \"\$dir\" -type f \( -name '*.patch' -o -name '*.hash' \) | sort | xargs -r cat | sha256sum)
            # The folder is named after the upstream project: the Buildroot package of that name takes it
            # (BR2_GLOBAL_PATCH_DIR), and a package of ours under another name applies it in a hook
            # (patches/ustreamer is pikvm-ustreamer's). A folder of patches no enabled package takes stops the
            # build on every run, so a local build and a clean one in CI agree.
            users=\$(grep -l \"patches/\$pkg\" /repo/os/package/*/*.mk | xargs -r -n1 basename | sed 's/[.]mk\$//')
            grep -q \"^BR2_PACKAGE_\$(echo \"\$pkg\" | tr a-z- A-Z_)=y\" $out/.config && users=\"\$users \$pkg\"
            if [ -z \"\$(echo \$users)\" ] && [ -n \"\$(find \"\$dir\" -type f -name '*.patch' | head -1)\" ]; then
                echo \"patches/\$pkg: no enabled package takes these patches (a renamed package?)\" >&2
                exit 1
            fi
            # The sum files are named .patch-sum2-: sums an earlier version of this script wrote are ignored.
            # When the sum changes, every package that takes the folder is cleaned, and its host variant too
            # when one was built (it takes the same folder).
            if [ \"\$(cat $out/.patch-sum2-\$pkg 2>/dev/null)\" != \"\$sum\" ]; then
                for u in \$(echo \$users | tr ' ' '\\n' | sort -u); do
                    echo \"patches/\$pkg changed: building \$u again\"
                    make -s O=$out \"\$u-dirclean\"
                    if ls -d $out/build/host-\$u-* >/dev/null 2>&1; then make -s O=$out \"host-\$u-dirclean\"; fi
                done
            fi
            echo \"\$sum\" > $out/.patch-sum2-\$pkg
        done
        # Our own packages (SITE_METHOD local) are copied from the repository into build/ once, and the copy
        # keeps any file newer than the repository's (rsync -u): a build would ship their old code. They are
        # small, so every build starts them from a fresh copy.
        for mk in /repo/os/package/*/*.mk; do
            if grep -q '_SITE_METHOD = local\$' \"\$mk\"; then make -s O=$out \"\$(basename \"\$mk\" .mk)-dirclean\"; fi
        done
        make O=$out $targets
        # legal-info leaves Buildroot itself out when it comes from git; the GPL also asks for the scripts that
        # control the build. So: Buildroot's source at this version, our patches to it and our external tree.
        case \" $targets \" in *\" legal-info \"*)
            mkdir -p $out/legal-info/buildroot
            git archive --format=tar.gz --prefix=buildroot-$BUILDROOT_VERSION/ HEAD > $out/legal-info/buildroot/buildroot-$BUILDROOT_VERSION.tar.gz
            cp /repo/patches/buildroot/*.patch $out/legal-info/buildroot/
            tar -C /repo --exclude=__pycache__ -czf $out/legal-info/buildroot/br2-external-os.tar.gz os
            printf 'Buildroot %s (buildroot-%s.tar.gz) with the patches here applied in order, and the external\\ntree passed as BR2_EXTERNAL (br2-external-os.tar.gz, defconfig ${board}_defconfig).\\n' $BUILDROOT_VERSION $BUILDROOT_VERSION > $out/legal-info/buildroot/README
            ;;
        esac"
