#!/bin/sh
usage_text='The official ZynthianOS Raspberry Pi image (aarch64) in QEMU, Tk UI in a window: the real
image'"'"'s userland unchanged (systemd units, /zynthian repositories and venv, aarch64 engines and
LV2 plugins, jackd, X), on QEMU'"'"'s "virt" machine (TCG: the CPU is emulated, about a slow Pi 4).

The image'"'"'s own kernel can'"'"'t drive the virt machine (no PCI host, no virtio), so the VM boots
the same kernel source and configuration (Raspberry Pi linux, the image'"'"'s /boot/config-*-v8)
rebuilt with the virt drivers built in and the same release string: the image'"'"'s own modules
(snd-dummy, ...) load unchanged. The image'"'"'s initramfs8 is the initrd; the device tree is QEMU'"'"'s
with a Raspberry Pi 4 model string (zynthian detects the board from it). Sound: snd-dummy.

Usage: tools/vm/zos_vm.sh [options] COMMAND [ARGS...]

  kernel             build the kernel (DIR/Image): Raspberry Pi'"'"'s Debian source package of the
                     image'"'"'s kernel version, the image'"'"'s config plus the virt drivers, built in a
                     Debian trixie container (docker or podman) with Debian'"'"'s aarch64 cross gcc,
                     the image'"'"'s compiler: the symbol CRCs then match the image'"'"'s modules.
                     Sources and build in DIR/kernel (about 6 GB), 5-15 minutes
  start              create the disk from the image (first time), boot the VM in a window and wait
                     for SSH; the first boot runs the image'"'"'s first_boot (autoconfig, keys, grows
                     the root file system, two reboots: 10-20 minutes), then once: root'"'"'s SSH
                     key, the Dummy sound card, the touch-only wiring, the kernel packages held
  stop               shut the VM down (poweroff in the guest)
  status             running or not, the ports
  ssh [CMD...]       root shell (or CMD) in the VM
  shot [FILE]        screenshot of the window (QEMU'"'"'s screendump), PNG, default ./zynthianos-pi.png
  log [N]            the last N (default 50) lines of zynthian'"'"'s journal
  branch NAME        switch zynthian'"'"'s repositories to branch NAME and update, as webconf'"'"'s
                     Software page does (e.g. tomita, upstream'"'"'s development branch: zynthian
                     widgets, i.e. uniwidgets in the Tk UI, need it; the stable image has none)

  -d DIR      the VM'"'"'s directory (UW_ZOS_VM_DIR, default $ZYN_VM_BASE/zynthianos-pi;
              ZYN_VM_BASE: the directory for VM disks, default ~/.cache)
  -i IMAGE    the ZynthianOS image (.img or .img.xz) the disk is made from (UW_ZOS_IMAGE;
              default: DIR/zynthianos.img.xz, downloaded from os.zynthian.org the first time)
  -k KERNEL   the kernel Image (UW_ZOS_KERNEL, default DIR/Image, see kernel)
  -r          start from a fresh disk (discards the VM'"'"'s changes)
  -s SIZE     disk size (default 32G; the first boot grows the root file system)
  -R WxH      screen size (default 800x480)
  -p PORT     SSH port on this machine (default 2412); webconf PORT-2412+8412, OSC (udp)
              PORT-2412+1412
  -m MEM      memory (default 4G)
  -c CPUS     virtual CPUs (default 8)
  -H          headless (no window): screenshots with shot

Needs qemu-system-aarch64 (11.x tested), xz, mtools, e2fsprogs (debugfs), dtc, socat, partx
(util-linux), an SSH key in ~/.ssh; for kernel: docker or podman and curl. The image'"'"'s login:
root, password opensynth.

Don'"'"'t upgrade the kernel packages in the VM (start holds them): the kernel is on this machine
and must match the image'"'"'s modules.

Example: tools/vm/zos_vm.sh kernel && tools/vm/zos_vm.sh start && tools/deploy.sh -Z -H 127.0.0.1 -P 2412'
set -eu

usage() { printf '%s\n' "$usage_text"; exit "${1:-0}"; }

dir=${UW_ZOS_VM_DIR:-${ZW_ZOS_VM_DIR:-${ZYN_VM_BASE:-${XDG_CACHE_HOME:-$HOME/.cache}}/zynthianos-pi}}
image=${UW_ZOS_IMAGE:-${ZW_ZOS_IMAGE:-}} kernel=${UW_ZOS_KERNEL:-${ZW_ZOS_KERNEL:-}}
image_url=${UW_ZOS_IMAGE_URL:-${ZW_ZOS_IMAGE_URL:-https://os.zynthian.org/zynthianos-last-stable.img.xz}}
reset=0 size=32G res=800x480 port=2412 mem=4G cpus=8 headless=0
while getopts d:i:k:rs:R:p:m:c:Hh opt; do
	case $opt in
		d) dir=$OPTARG ;;
		i) image=$OPTARG ;;
		k) kernel=$OPTARG ;;
		r) reset=1 ;;
		s) size=$OPTARG ;;
		R) res=$OPTARG ;;
		p) port=$OPTARG ;;
		m) mem=$OPTARG ;;
		c) cpus=$OPTARG ;;
		H) headless=1 ;;
		h) usage ;;
		*) usage 1 ;;
	esac
done
shift $((OPTIND - 1))
[ $# -ge 1 ] || usage 1
cmd=$1
shift
[ -n "$kernel" ] || kernel=$dir/Image
[ -n "$image" ] || image=$dir/zynthianos.img.xz
web=$((port - 2412 + 8412))
osc=$((port - 2412 + 1412))
disk=$dir/zos.img
password=opensynth

ssh_opts="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=10 -o ServerAliveInterval=30"
# shellcheck disable=SC2086 # $ssh_opts: several options
vm_ssh() { ssh $ssh_opts -o BatchMode=yes -p "$port" root@127.0.0.1 "$@"; }
vm_pid() { [ -f "$dir/qemu.pid" ] && kill -0 "$(cat "$dir/qemu.pid")" 2>/dev/null && cat "$dir/qemu.pid"; }
monitor() { printf '%s\n' "$*" | socat - "UNIX-CONNECT:$dir/monitor.sock" > /dev/null; }

connect_info() {
	echo "SSH:      ssh -p $port root@127.0.0.1 (password $password; or: $0 ssh)"
	echo "webconf:  http://127.0.0.1:$web"
	echo "OSC:      udp 127.0.0.1:$osc"
	echo "widgets:  tools/deploy.sh -Z -H 127.0.0.1 -P $port   (uniwidgets into this VM)"
	echo "stop:     $0 stop"
}

# Partition N of a disk image: its byte offset
part_offset() { echo $(( $(partx -g -o START -n "$2" "$1") * 512 )); }
# A file from the image's root file system (partition 2, ext4) or boot partition (1, FAT)
root_cat() { debugfs -R "cat $2" "$1?offset=$(part_offset "$1" 2)" 2>/dev/null; }
boot_get() { mcopy -o -i "$1@@$(part_offset "$1" 1)" "::$2" "$3"; }
# The image's Pi 4 kernel release (e.g. 6.18.50+rpt-rpi-v8), from its /boot
kernel_release() { debugfs -R 'ls /boot' "$1?offset=$(part_offset "$1" 2)" 2>/dev/null | tr ' ' '\n' | sed -n 's/^config-\(.*-v8\)$/\1/p' | sort -V | tail -n 1; }

# The kernel: Raspberry Pi's source package of the image's kernel (archive.raspberrypi.com), the
# image's config plus the virt platform: PCI host, virtio (block, net, GPU, input, console, RNG),
# PL031 RTC, fw_cfg; DRM built in (the virtio GPU driver needs it at boot). The balloon stays off:
# it adds VM events and changes vm_event_states' CRC. The compiler is Debian trixie's aarch64 cross
# gcc 14, the image's: genksyms CRCs depend on the compiler's macros (e.g. __counted_by), with
# gcc 16 thousands of them differ and the image's modules refuse to load.
build_kernel() {
	command -v docker > /dev/null && engine=docker || engine=podman
	command -v "$engine" > /dev/null || { echo "kernel: needs docker or podman" >&2; exit 1; }
	[ -f "$disk" ] || make_disk
	src_img=$disk
	rel=$(kernel_release "$src_img")
	ver=${rel%%+*}
	k=$dir/kernel
	mkdir -p "$k"
	pool=https://archive.raspberrypi.com/debian/pool/main/l/linux
	debver=$(curl -fsSL "$pool/" | sed -n "s/.*linux_\($ver-[0-9]*+rpt[0-9]*\)\.dsc.*/\1/p" | sort -V | tail -n 1)
	[ -n "$debver" ] || { echo "kernel: no source package for $ver in $pool" >&2; exit 1; }
	echo "kernel $rel: source linux_$debver"
	for f in "linux_$ver.orig.tar.xz" "linux_$debver.debian.tar.xz" "linux_$debver.dsc"; do
		[ -f "$k/$f" ] || curl -fL# -o "$k/$f" "$pool/$f"
	done
	(cd "$k" && sed -n '/^Checksums-Sha256:/,/^[A-Z]/s/^ \([0-9a-f]\{64\}\) [0-9]* \(.*\)/\1  \2/p' "linux_$debver.dsc" | sha256sum -c --quiet -) ||
		{ echo "kernel: checksum mismatch" >&2; exit 1; }
	if [ ! -d "$k/linux-$ver" ]; then
		echo "unpacking and patching"
		tar -C "$k" -xJf "$k/linux_$ver.orig.tar.xz"
		tar -C "$k" -xJf "$k/linux_$debver.debian.tar.xz"
		grep -v '^#' "$k/debian/patches/series" | grep . | while read -r p; do
			patch -d "$k/linux-$ver" -p1 -s -f < "$k/debian/patches/$p" || { echo "patch $p failed" >&2; exit 1; }
		done
	fi
	mkdir -p "$k/build"
	if [ ! -f "$k/build/.config" ]; then
		root_cat "$src_img" "/boot/config-$rel" > "$k/build/.config"
		"$k/linux-$ver/scripts/config" --file "$k/build/.config" \
			-e PCI_HOST_GENERIC -e VIRTIO_MENU -e VIRTIO -e VIRTIO_PCI -e VIRTIO_MMIO -e VIRTIO_BLK \
			-e VIRTIO_NET -e VIRTIO_CONSOLE -e HW_RANDOM_VIRTIO -e VIRTIO_INPUT -e DRM -e DRM_KMS_HELPER \
			-e DRM_VIRTIO_GPU -e RTC_DRV_PL031 -e FW_CFG_SYSFS -d VIRTIO_BALLOON -d GCC_PLUGINS
	fi
	t=$(mktemp -d)
	cat > "$t/Dockerfile" <<'EOF'
FROM debian:trixie
RUN apt-get update && apt-get install -y --no-install-recommends gcc-aarch64-linux-gnu gcc-arm-linux-gnueabihf \
	binutils-aarch64-linux-gnu make bc bison flex libssl-dev libelf-dev python3 cpio kmod perl gcc libc6-dev && \
	rm -rf /var/lib/apt/lists/*
EOF
	"$engine" build -q -t zos-vm-kbuild:trixie "$t" > /dev/null
	rm -rf "$t"
	mk="make O=$k/build ARCH=arm64 CROSS_COMPILE=aarch64-linux-gnu- CROSS_COMPILE_COMPAT=arm-linux-gnueabihf- KERNELRELEASE=$rel"
	echo "building (log $k/build.log)"
	"$engine" run --rm --user "$(id -u):$(id -g)" -v "$k:$k" -w "$k/linux-$ver" zos-vm-kbuild:trixie \
		sh -c "$mk olddefconfig > /dev/null && $mk -j$(nproc) Image" > "$k/build.log" 2>&1 ||
		{ tail -n 20 "$k/build.log" >&2; exit 1; }
	# the CRCs of the kernel's exported symbols against the image's (its linux-headers Module.symvers)
	root_cat "$src_img" "/usr/src/linux-headers-$rel/Module.symvers" > "$k/image.symvers" || true
	if [ -s "$k/image.symvers" ]; then
		bad=$(awk 'NR==FNR{a[$2]=$1;next} ($2 in a) && a[$2]!=$1' "$k/image.symvers" "$k/build/vmlinux.symvers" | wc -l)
		echo "symbol CRCs differing from the image's: $bad"
		[ "$bad" = 0 ] || echo "warning: modules using those symbols won't load" >&2
	fi
	cp "$k/build/arch/arm64/boot/Image" "$dir/Image"
	echo "kernel: $dir/Image ($rel)"
}

make_disk() {
	mkdir -p "$dir"
	if [ ! -f "$image" ] && [ "$image" = "$dir/zynthianos.img.xz" ]; then
		echo "downloading $image_url"
		curl -fL# -o "$image.part" "$image_url"
		mv "$image.part" "$image"
	fi
	[ -f "$image" ] || { echo "$image: no such file (-i IMAGE)" >&2; exit 1; }
	echo "creating $disk from $image ($size)"
	case $image in
		*.xz) xz -dc -T0 "$image" | dd of="$disk" bs=1M conv=sparse status=none ;;
		*) cp --sparse=always --reflink=auto "$image" "$disk" ;;
	esac
	truncate -s ">$size" "$disk"
	rm -f "$dir/setup.done"
}

# The image's kernel command line minus the Raspberry Pi bits (DSI panel, splash, USB gadget):
# its root (PARTUUID), the serial console for the log, snd-dummy loaded at boot, the screen size
# (the virtio GPU's preferred mode is 640x480 whatever xres/yres say)
cmdline() {
	root=$(tr ' ' '\n' < "$dir/cmdline.txt" | grep '^root=')
	echo "$root rootfstype=ext4 fsck.repair=yes rootwait console=tty3 console=ttyAMA0 logo.nologo vt.global_cursor_default=0 video=Virtual-1:$res modules-load=snd-dummy"
}

start_vm() {
	if [ -n "$(vm_pid)" ]; then
		echo "running (PID $(vm_pid), SSH $port)"
		return 0
	fi
	[ -f "$kernel" ] || { echo "no kernel $kernel: $0 kernel (or -k KERNEL)" >&2; exit 1; }
	if ss -Hltn "sport = :$port" 2>/dev/null | grep -q .; then
		echo "port $port is taken (another VM?): -p PORT" >&2
		exit 1
	fi
	{ [ -f "$disk" ] && [ $reset = 0 ]; } || make_disk
	# the image's initramfs and command line, fresh each start (the guest may update them)
	boot_get "$disk" initramfs8 "$dir/initramfs8"
	boot_get "$disk" cmdline.txt "$dir/cmdline.txt"
	xres=${res%x*} yres=${res#*x}
	set -- -machine virt -cpu cortex-a72 -smp "$cpus" -m "$mem" -accel tcg,thread=multi
	# the machine's device tree with a Raspberry Pi 4's model string (zynthian's board detection)
	# and board revision (/proc/device-tree/system/linux,revision, as the Pi firmware sets it:
	# WiringPi, which zyncoder initialises even without GPIO wiring, exits without it); c03115:
	# Pi 4 B rev 1.5, 4 GB
	qemu-system-aarch64 "$@" -machine "dumpdtb=$dir/virt.dtb" -nographic > /dev/null 2>&1
	dtc -q -I dtb -O dts "$dir/virt.dtb" | sed -e 's/^\tmodel = .*/\tmodel = "Raspberry Pi 4 Model B Rev 1.5";/' \
		-e 's/^\tcompatible = .*/&\n\tsystem {\n\t\tlinux,revision = <0xc03115>;\n\t\tlinux,serial = <0x00 0x10000001>;\n\t};/' |
		dtc -q -I dts -O dtb -o "$dir/zos.dtb" -
	set -- "$@" -nodefaults -name zynthianos-pi \
		-kernel "$kernel" -initrd "$dir/initramfs8" -dtb "$dir/zos.dtb" -append "$(cmdline)" \
		-drive "file=$disk,format=raw,if=none,id=disk,discard=unmap,cache=writeback" -device virtio-blk-pci,drive=disk \
		-netdev "user,id=net,hostname=zynthian,hostfwd=tcp:127.0.0.1:$port-:22,hostfwd=tcp:127.0.0.1:$web-:80,hostfwd=udp:127.0.0.1:$osc-:1370" \
		-device virtio-net-pci,netdev=net,romfile= -device virtio-rng-pci \
		-device "virtio-gpu-pci,xres=$xres,yres=$yres" -device virtio-keyboard-pci -device virtio-tablet-pci \
		-serial "file:$dir/serial.log" -monitor "unix:$dir/monitor.sock,server,nowait" -pidfile "$dir/qemu.pid"
	if [ $headless = 1 ]; then set -- "$@" -display none; else set -- "$@" -display gtk,show-cursor=on; fi
	echo "starting (disk $disk, screen $res, serial log $dir/serial.log)"
	setsid qemu-system-aarch64 "$@" < /dev/null > "$dir/run.log" 2>&1 &
	date +%s > "$dir/started"
	sleep 2
	echo "waiting for SSH (first boot: 10-20 minutes, two reboots)"
	i=0
	until ssh-keyscan -T 5 -p "$port" 127.0.0.1 2>/dev/null | grep -q .; do
		[ -n "$(vm_pid)" ] || { echo "QEMU exited:" >&2; tail -n 20 "$dir/run.log" >&2; exit 1; }
		i=$((i + 1))
		[ $i -lt 360 ] || { echo "no SSH after 30 minutes (see $dir/serial.log)" >&2; exit 1; }
		sleep 5
	done
	echo "SSH up after $(( $(date +%s) - $(cat "$dir/started") )) s"
	[ -f "$dir/setup.done" ] || setup_vm
}

# Once per disk, after the image's first boot has finished (first_boot.service disabled itself):
# root's SSH key, the configuration of upstream's virtual zynthian (zynthian_envars_LXC_x86_64.sh:
# the "Dummy device" card, touch only) with the window's size, zynthian enabled, the kernel
# packages held
setup_vm() {
	key=
	for k in "$HOME/.ssh/id_ed25519.pub" "$HOME/.ssh/id_rsa.pub" "$HOME/.ssh/id_ecdsa.pub"; do
		[ -f "$k" ] && { key=$k; break; }
	done
	[ -n "$key" ] || { echo "no SSH public key in ~/.ssh (ssh-keygen -t ed25519)" >&2; exit 1; }
	askpass=$(mktemp)
	printf '#!/bin/sh\necho %s\n' "'$password'" > "$askpass"
	chmod 700 "$askpass"
	i=0
	# shellcheck disable=SC2086
	until SSH_ASKPASS=$askpass SSH_ASKPASS_REQUIRE=force DISPLAY=${DISPLAY:-:0} ssh $ssh_opts -o NumberOfPasswordPrompts=1 \
		-p "$port" root@127.0.0.1 "mkdir -p ~/.ssh && chmod 700 ~/.ssh
		grep -qxF '$(cat "$key")' ~/.ssh/authorized_keys 2>/dev/null || echo '$(cat "$key")' >> ~/.ssh/authorized_keys
		chmod 600 ~/.ssh/authorized_keys" 2>/dev/null; do
		i=$((i + 1))
		[ $i -lt 60 ] || { rm -f "$askpass"; echo "no SSH login as root (password $password)" >&2; exit 1; }
		sleep 5
	done
	rm -f "$askpass"
	echo "waiting for the image's first boot (first_boot.service, reboots)"
	i=0
	while ! vm_ssh '! systemctl is-enabled -q first_boot 2>/dev/null && ! systemctl is-active -q first_boot' 2>/dev/null; do
		i=$((i + 1))
		[ $i -lt 240 ] || { echo "first boot didn't finish in 40 minutes (see $dir/serial.log)" >&2; exit 1; }
		sleep 10
	done
	# first_boot reboots at its end: wait for that boot
	sleep 30
	until vm_ssh 'systemctl is-system-running --wait >/dev/null 2>&1; true' 2>/dev/null; do sleep 10; done
	echo "configuring: Dummy sound card, touch-only wiring, ${res} display, kernel packages held"
	xres=${res%x*} yres=${res#*x}
	vm_ssh "set -e
		f=/zynthian/config/zynthian_envars.sh
		set_var() { if grep -q \"^export \$1=\" \$f; then sed -i \"s|^export \$1=.*|export \$1=\\\"\$2\\\"|\" \$f; else echo \"export \$1=\\\"\$2\\\"\" >> \$f; fi; }
		set_var SOUNDCARD_NAME 'Dummy device'
		set_var SOUNDCARD_CONFIG ''
		set_var JACKD_OPTIONS '-P 70 -s -S -d alsa -d hw:Dummy -r 48000 -p 256 -n 2 -X raw'
		set_var ZYNTHIAN_WIRING_LAYOUT 'TOUCH_ONLY'
		set_var DISPLAY_NAME 'Generic HDMI Display'
		set_var DISPLAY_WIDTH '$xres'
		set_var DISPLAY_HEIGHT '$yres'
		set_var DISPLAY_CONFIG ''
		set_var DISPLAY_ROTATION 'None'
		set_var DISPLAY_KERNEL_OPTIONS ''
		echo snd-dummy > /etc/modules-load.d/zos-vm.conf
		apt-mark hold \$(dpkg-query -W -f '\${Package}\n' 'linux-image-*' 'linux-headers-*' 'raspberrypi-kernel*' 2>/dev/null) > /dev/null 2>&1 || true
		# zyncoder is built for the wiring layout (TOUCH_ONLY: no I2C), as webconf does on a change
		(. \$f && cd /zynthian/zyncoder/build && cmake .. > /dev/null && make > /dev/null)
		# X takes the virtio GPU's preferred mode, 640x480 (QEMU's EDID follows the window, which
		# opens at 640x480 before the guest sets a mode): the screen size as the preferred mode
		printf 'Section \"Monitor\"\\n\\tIdentifier \"Virtual-1\"\\n\\tOption \"PreferredMode\" \"$res\"\\nEndSection\\n' > /etc/X11/xorg.conf.d/99-zos-vm.conf
		# adafruit-platformdetect can't identify the board (no brcm,bcm2711 in the device tree): the
		# touch keypad's LED emulation (TOUCH_ONLY) imports board and the UI exits; force a Pi 4
		mkdir -p /etc/systemd/system/zynthian.service.d
		printf '[Service]\\nEnvironment=BLINKA_FORCEBOARD=RASPBERRY_PI_4B BLINKA_FORCECHIP=BCM2XXX\\n' > /etc/systemd/system/zynthian.service.d/zos-vm.conf
		systemctl daemon-reload
		# first_boot enables zynthian only on autoconfig's reboot path (a kit detected)
		systemctl enable -q zynthian
		systemctl restart jack2 2>/dev/null || true
		systemctl restart zynthian"
	touch "$dir/setup.done"
}

stop_vm() {
	pid=$(vm_pid) || { echo "not running"; return 0; }
	vm_ssh 'sync; poweroff' 2>/dev/null || monitor system_powerdown 2>/dev/null || true
	i=0
	while kill -0 "$pid" 2>/dev/null; do
		i=$((i + 1))
		[ $i -lt 120 ] || { echo "no poweroff after 2 minutes: quitting QEMU" >&2; monitor quit 2>/dev/null || kill "$pid"; break; }
		sleep 1
	done
	echo "stopped"
}

case $cmd in
	kernel) build_kernel ;;
	branch)
		[ $# = 1 ] || usage 1
		# webconf's RepositoryHandler.set_repo_branch for each repository, then its update
		vm_ssh "set -e
			for r in zynthian-ui zynthian-webconf zyncoder zynthian-sys zynthian-data zynthian-help; do
				cd /zynthian/\$r && git fetch -q origin && git checkout -q . && git clean -fq && git checkout -q '$1'
				echo \"\$r: \$(git log -1 --format='%h %cd' --date=short) $1\"
			done
			# a login shell: root's .bashrc puts zynthian-sys' scripts and sbin on PATH (the update's
			# recipes call them bare); the launcher starts the update as a transient unit
			# (zynthian-update) and follows its log: detached, the wait is below
			nohup setsid bash -lc update_zynthian.sh > /dev/null 2>&1 < /dev/null &
			sleep 5"
		echo "updating, 30-60 minutes (log in the VM: /tmp/zynthian_update.log)"
		until vm_ssh '! systemctl is-active -q zynthian-update' 2>/dev/null; do sleep 15; done
		vm_ssh 'tail -n 3 /tmp/zynthian_update.log' ;;
	start) start_vm; echo "ready"; connect_info ;;
	stop) stop_vm ;;
	status)
		if pid=$(vm_pid); then
			echo "running: PID $pid, directory $dir"
			connect_info
			if vm_ssh true 2>/dev/null; then
				echo "zynthian: $(vm_ssh 'systemctl is-active zynthian')"
			else
				echo "no SSH (booting?)"
			fi
		else
			echo "not running (directory $dir)"
		fi ;;
	ssh)
		# shellcheck disable=SC2086
		if [ $# -eq 0 ]; then exec ssh $ssh_opts -t -p "$port" root@127.0.0.1; else vm_ssh "$*"; fi ;;
	shot)
		f=${1:-zynthianos-pi.png}
		case $f in /*) ;; *) f=$PWD/$f ;; esac
		[ -n "$(vm_pid)" ] || { echo "not running" >&2; exit 1; }
		rm -f "$f"
		monitor "screendump $f -f png"
		sleep 1
		[ -s "$f" ] && echo "$f" ;;
	log) vm_ssh "journalctl -u zynthian -n ${1:-50} --no-pager" ;;
	*) usage 1 ;;
esac
