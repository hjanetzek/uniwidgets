#!/bin/sh
usage_text='A QEMU/KVM VM with zynthian'"'"'s Qt UI (the zynthian Qt image, x86_64), for trying the UI and
testing widgets. OpenGL through virgl (virtio-vga-gl: the guest renders on this machine'"'"'s GPU).

Usage: tools/vm/qt_vm.sh [options] COMMAND [ARGS...]

  start          download the image (first time), unpack it to a disk, boot the VM in a window,
                 wait for SSH and set it up once (SSH key login, passwordless sudo, no firewall,
                 grim for screenshots, the UI at scale 1); later starts boot the same disk
  stop           shut the VM down
  status         running or not, the ports
  upgrade        update the packages in the VM (adds the image repository, apk upgrade);
                 upgrade -t: the zynthian-ui-testing package (newest UI, not yet released)
  ssh [CMD...]   a shell (or CMD) in the VM as its user
  shot [FILE]    screenshot of the UI (grim in the VM), PNG, default ./zynthian-qt-vm.png

  -d DIR      the VM'"'"'s directory: image, disk, logs (UW_VM_DIR, default $ZYN_VM_BASE/uniwidgets-vm;
              ZYN_VM_BASE: the directory for VM disks, default ~/.cache)
  -i IMAGE    a local image (.img.zst or .img) instead of downloading one
  -u URL      the image to download (UW_VM_IMAGE_URL; default the latest zynthian Qt image,
              zynthian-qemu-amd64.img.zst)
  -r          start from a fresh disk (discards the VM'"'"'s changes); a newer image: delete
              DIR/zynthian-qemu-amd64.img.zst first, start -r downloads it again
  -s SIZE     disk size (default 8G)
  -R WxH      screen size (default 800x480, as the V5 kit), e.g. 1024x600, 1280x800
  -p PORT     SSH port on this machine (UW_VM_PORT, default 2222); webconf PORT-2222+8080,
              the UI'"'"'s websocket PORT-2222+8370, OSC (udp) PORT-2222+1370
  -m MEM      memory (default 4G)
  -c CPUS     virtual CPUs (default half of this machine'"'"'s)
  -H          headless (no window; OpenGL through egl-headless): for scripts, screenshots with shot

Needs qemu-system-x86_64 with virtio-vga-gl (on Arch qemu-full or the qemu-hw-display-virtio-*
and qemu-ui-opengl modules; Debian/Ubuntu qemu-system-x86 qemu-system-gui), OVMF (edk2-ovmf /
ovmf), zstd, curl, an SSH key in ~/.ssh, /dev/kvm and a GPU with a DRM render node
(/dev/dri/renderD*). The image'"'"'s login: user, password 147147.

Example: tools/vm/qt_vm.sh start && tools/deploy.sh -V'
set -eu

usage() { printf '%s\n' "$usage_text"; exit "${1:-0}"; }

dir=${UW_VM_DIR:-${ZW_VM_DIR:-${ZYN_VM_BASE:-${XDG_CACHE_HOME:-$HOME/.cache}}/uniwidgets-vm}}
# an existing VM under the old name (before the rename to uniwidgets)
[ -n "${UW_VM_DIR:-${ZW_VM_DIR:-}}" ] || [ -e "$dir" ] || [ ! -d "${dir%/*}/zynwidgets-vm" ] || dir=${dir%/*}/zynwidgets-vm
url=${UW_VM_IMAGE_URL:-${ZW_VM_IMAGE_URL:-https://github.com/hjanetzek/nura-builds/releases/download/zynthian-latest/zynthian-qemu-amd64.img.zst}}
image= reset=0 size=8G res=800x480 port=${UW_VM_PORT:-${ZW_VM_PORT:-2222}} mem=4G cpus= headless=0
user=user password=147147 port_given=0
while getopts d:i:u:rs:R:p:m:c:Hh opt; do
	case $opt in
		d) dir=$OPTARG ;;
		i) image=$OPTARG ;;
		u) url=$OPTARG ;;
		r) reset=1 ;;
		s) size=$OPTARG ;;
		R) res=$OPTARG ;;
		p) port=$OPTARG port_given=1 ;;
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
# stop, status, ssh, shot: the port the VM was started with
[ $port_given = 1 ] || [ "$cmd" = start ] || [ ! -f "$dir/port" ] || port=$(cat "$dir/port")
web=$((port - 2222 + 8080)) ws=$((port - 2222 + 8370)) osc=$((port - 2222 + 1370))
disk=$dir/zynthian-qt.img

ssh_opts="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=10"
# shellcheck disable=SC2086 # $ssh_opts: several options
vm_ssh() { ssh $ssh_opts -o BatchMode=yes -p "$port" "$user@127.0.0.1" "$@"; }
vm_pid() { [ -f "$dir/qemu.pid" ] && kill -0 "$(cat "$dir/qemu.pid")" 2>/dev/null && cat "$dir/qemu.pid"; }
session_env='XDG_RUNTIME_DIR=/run/user/$(id -u) WAYLAND_DISPLAY=$(cd /run/user/$(id -u) && ls -t wayland-[0-9] 2>/dev/null | head -n 1)'

connect_info() {
	o=
	[ "$dir" = "${ZYN_VM_BASE:-${XDG_CACHE_HOME:-$HOME/.cache}}/uniwidgets-vm" ] || o=" -d $dir"
	[ "$port" = 2222 ] || o="$o -p $port"
	echo "SSH:      ssh -p $port $user@127.0.0.1 (or: $0$o ssh)"
	echo "webconf:  http://127.0.0.1:$web (when the image has zynthian-webconf)"
	echo "OSC:      udp 127.0.0.1:$osc, websocket ws://127.0.0.1:$ws"
	echo "widgets:  tools/deploy.sh -V$([ "$port" = 2222 ] || echo " -P $port")   (uniwidgets into this VM)"
	echo "stop:     $0$o stop"
}

# The release download, else GitHub's API asset URL (release downloads failed with HTTP 504 at
# times while the API worked)
download() {
	echo "downloading $url"
	curl -fLR --progress-bar -o "$1.part" "$url" && { mv "$1.part" "$1"; return 0; }
	case $url in https://github.com/*/releases/download/*) ;; *) rm -f "$1.part"; return 1 ;; esac
	echo "retrying through the GitHub API"
	repo=$(echo "$url" | sed 's|https://github.com/\([^/]*/[^/]*\)/releases/download/.*|\1|')
	tag=$(echo "$url" | sed 's|.*/releases/download/\([^/]*\)/.*|\1|')
	name=${url##*/}
	asset=$(curl -fsL "https://api.github.com/repos/$repo/releases/tags/$tag" | tr '{},' '\n\n\n' |
		grep -B8 "\"name\": *\"$name\"" | sed -n 's|.*"url": *"\(https://api.github.com/[^"]*/assets/[0-9]*\)".*|\1|p' | tail -n 1)
	[ -n "$asset" ] && curl -fLR --progress-bar -H "Accept: application/octet-stream" -o "$1.part" "$asset" &&
		{ mv "$1.part" "$1"; return 0; }
	rm -f "$1.part"
	return 1
}

gl_error() {
	echo "no OpenGL for QEMU: $1" >&2
	echo "the VM needs a GPU with a DRM render node; after a kernel update reboot, or recreate the" >&2
	echo "device nodes: sudo udevadm trigger --subsystem-match=drm --action=add" >&2
	exit 1
}

start_vm() {
	if [ -n "$(vm_pid)" ]; then
		echo "running (PID $(vm_pid))"
		return 0
	fi
	for c in qemu-system-x86_64 zstd curl ssh; do
		command -v "$c" >/dev/null || { echo "$c not found" >&2; exit 1; }
	done
	ovmf=
	for f in /usr/share/edk2/x64/OVMF.4m.fd /usr/share/edk2/x64/OVMF.fd /usr/share/OVMF/OVMF.fd \
		/usr/share/edk2/ovmf/OVMF.fd /usr/share/qemu/ovmf-x86_64.bin /usr/share/ovmf/OVMF.fd; do
		[ -f "$f" ] && { ovmf=$f; break; }
	done
	[ -n "$ovmf" ] || { echo "no OVMF firmware found: install edk2-ovmf (or ovmf)" >&2; exit 1; }
	devices=$(qemu-system-x86_64 -device help 2>/dev/null)
	echo "$devices" | grep -q 'name "virtio-vga-gl"' ||
		{ echo "QEMU has no virtio-vga-gl (its OpenGL display modules are missing)" >&2; exit 1; }
	display=gtk
	[ $headless = 0 ] || display=egl-headless
	qemu-system-x86_64 -display help 2>/dev/null | grep -qx "$display" ||
		{ echo "QEMU has no $display display (its UI module is missing)" >&2; exit 1; }
	node=
	for n in /dev/dri/renderD*; do [ -e "$n" ] && { node=$n; break; }; done
	[ -n "$node" ] || gl_error "no DRM render node (/dev/dri/renderD*)"
	[ -r "$node" ] && [ -w "$node" ] || gl_error "no access to $node (the render group?)"
	[ -w /dev/kvm ] || echo "warning: no access to /dev/kvm, QEMU emulates the CPU (slow)" >&2
	if ss -Hltn "sport = :$port" 2>/dev/null | grep -q .; then
		echo "port $port is taken (another VM?): -p PORT" >&2
		exit 1
	fi

	mkdir -p "$dir"
	if [ -z "$image" ]; then
		image=$dir/zynthian-qemu-amd64.img.zst
		if [ ! -f "$image" ]; then
			download "$image" || { echo "can't download $url" >&2; exit 1; }
			reset=1
		fi
	fi
	[ -f "$image" ] || { echo "$image: no such file" >&2; exit 1; }
	if [ ! -f "$disk" ] || [ $reset = 1 ]; then
		echo "unpacking $image to $disk ($size)"
		case $image in
			*.zst) zstd -d -q -f "$image" -o "$disk" ;;
			*) cp --sparse=always "$image" "$disk" ;;
		esac
		truncate -s ">$size" "$disk"
		rm -f "$dir/setup.done"
	fi

	[ -n "$cpus" ] || cpus=$(( $(nproc) / 2 ))
	[ "$cpus" -ge 1 ] || cpus=1
	xres=${res%x*} yres=${res#*x}
	set -- -nodefaults -machine q35 -smp "$cpus" -m "$mem" -name zynthian-qt-vm \
		-drive "if=pflash,format=raw,readonly=on,file=$ovmf" \
		-drive "file=$disk,format=raw,if=none,id=disk" -device virtio-blk-pci,drive=disk,bootindex=0 \
		-device virtio-tablet-pci -device virtio-keyboard-pci \
		-netdev "user,id=net,hostfwd=tcp:127.0.0.1:$port-:22,hostfwd=tcp:127.0.0.1:$web-:8080,hostfwd=tcp:127.0.0.1:$ws-:8370,hostfwd=udp:127.0.0.1:$osc-:1370" \
		-device virtio-net-pci,netdev=net,romfile= \
		-fw_cfg name=opt/org.tianocore/IPv4PXESupport,string=n \
		-fw_cfg name=opt/org.tianocore/IPv6PXESupport,string=n \
		-smbios "type=1,sku=nura-screen=${xres}x${yres}" \
		-device "virtio-vga-gl,xres=$xres,yres=$yres" \
		-serial "file:$dir/serial.log" -pidfile "$dir/qemu.pid"
	# (the image's kiosk sets the screen mode from the SMBIOS SKU: a window reports its own size)
	[ ! -w /dev/kvm ] || set -- "$@" -enable-kvm -cpu host
	if [ $headless = 1 ]; then
		set -- "$@" -display egl-headless
	else
		set -- "$@" -display gtk,gl=on,show-cursor=on
	fi
	# Audio: this machine's PipeWire with a window; else a sound card without output (zynthian's
	# audio clock runs)
	if [ $headless = 0 ] && qemu-system-x86_64 -audiodev help 2>/dev/null | grep -qx pipewire &&
		echo "$devices" | grep -q 'name "virtio-sound-pci"'; then
		set -- "$@" -audiodev pipewire,id=snd -device virtio-sound-pci,audiodev=snd
	else
		set -- "$@" -audiodev none,id=snd -device intel-hda -device hda-duplex,audiodev=snd
	fi
	echo "starting the VM (disk $disk, screen $res, log $dir/run.log)"
	setsid qemu-system-x86_64 "$@" < /dev/null > "$dir/run.log" 2>&1 &
	echo "$port" > "$dir/port"

	echo "waiting for SSH (the first boot of a new disk takes a minute or two)"
	i=0
	until ssh-keyscan -T 5 -p "$port" 127.0.0.1 >/dev/null 2>&1; do
		sleep 5
		[ -n "$(vm_pid)" ] || { echo "QEMU exited:" >&2; tail -n 20 "$dir/run.log" >&2; exit 1; }
		i=$((i + 1))
		[ $i -lt 60 ] || { echo "no SSH after 5 minutes (see $dir/serial.log)" >&2; exit 1; }
	done
	[ -f "$dir/setup.done" ] || setup_vm
	echo "ready"
	connect_info
}

# Once per disk: this user's SSH key and passwordless sudo (with the image's password, through
# SSH_ASKPASS), no firewall (the image's nftables drops the forwarded ports but SSH), grim for
# screenshots, the UI at scale 1 (the window's pixels are the UI's)
setup_vm() {
	key=
	for k in "$HOME/.ssh/id_ed25519.pub" "$HOME/.ssh/id_rsa.pub" "$HOME/.ssh/id_ecdsa.pub"; do
		[ -f "$k" ] && { key=$k; break; }
	done
	[ -n "$key" ] || { echo "no SSH public key in ~/.ssh (ssh-keygen -t ed25519)" >&2; exit 1; }
	echo "setting up the VM: SSH key login ($key), passwordless sudo, no firewall, grim"
	askpass=$(mktemp)
	printf '#!/bin/sh\necho %s\n' "'$password'" > "$askpass"
	chmod 700 "$askpass"
	i=0
	# shellcheck disable=SC2086
	until SSH_ASKPASS=$askpass SSH_ASKPASS_REQUIRE=force DISPLAY=${DISPLAY:-:0} ssh $ssh_opts -o NumberOfPasswordPrompts=1 \
		-p "$port" "$user@127.0.0.1" "set -e
		mkdir -p ~/.ssh && chmod 700 ~/.ssh
		grep -qxF '$(cat "$key")' ~/.ssh/authorized_keys 2>/dev/null || echo '$(cat "$key")' >> ~/.ssh/authorized_keys
		chmod 600 ~/.ssh/authorized_keys
		echo '$password' | sudo -S -p '' sh -c \"echo '$user ALL=(ALL) NOPASSWD: ALL' > /etc/sudoers.d/90-zynthian-vm && chmod 440 /etc/sudoers.d/90-zynthian-vm\"" 2>/dev/null; do
		i=$((i + 1))
		[ $i -lt 30 ] || { rm -f "$askpass"; echo "no SSH login as $user (password $password)" >&2; exit 1; }
		sleep 5
	done
	rm -f "$askpass"
	vm_ssh 'sudo systemctl disable -q --now nftables 2>/dev/null; sudo systemctl mask -q nftables; sudo nft flush ruleset 2>/dev/null
		sudo apk add -q grim 2>/dev/null || echo "grim not installed (no network?): shot will not work"
		if ! grep -qx "ZYNTHIAN_OUTPUT_SCALE=1" /etc/default/zynthian 2>/dev/null; then
			sudo sed -i "/^ZYNTHIAN_OUTPUT_SCALE=/d" /etc/default/zynthian 2>/dev/null || true
			echo ZYNTHIAN_OUTPUT_SCALE=1 | sudo tee -a /etc/default/zynthian >/dev/null
			sudo systemctl restart tinydm
		fi
		true'
	# The ALSA sequencer's queues on the 1 ms system timer : PipeWire's
	# MIDI bridge keeps one running on the 160 us HR timer, a host CPU at 100 % in a VM (docs/qemu-testing.md)
	vm_ssh 'f=/etc/modprobe.d/snd-seq-timer.conf; if ! grep -qs "seq_default_timer_device=0" $f; then
		printf "%s\n" "# ALSA sequencer queues on the 1 ms system timer, not the HR timer (VM exits)" "options snd-seq seq_default_timer_device=0" | sudo tee $f >/dev/null
		echo 0 | sudo tee /sys/module/snd_seq/parameters/seq_default_timer_device >/dev/null 2>&1
		if systemctl is-active -q tinydm; then systemctl --user restart pipewire 2>/dev/null; sudo systemctl restart tinydm; fi
	fi; true'
	touch "$dir/setup.done"
}

stop_vm() {
	pid=$(vm_pid) || { echo "not running"; return 0; }
	vm_ssh 'sudo poweroff' 2>/dev/null || true
	i=0
	while kill -0 "$pid" 2>/dev/null; do
		i=$((i + 1))
		[ $i -lt 60 ] || { kill "$pid"; break; }
		sleep 1
	done
	echo "stopped"
}

# The image's package repository (zynthian-ui and the plugins, newer than the image)
repo=https://github.com/hjanetzek/nura-builds/releases/download
repo_key=https://raw.githubusercontent.com/hjanetzek/nura-builds/main/keys/nura-builds-ci.rsa.pub
upgrade_vm() {
	want=
	[ "${1:-}" != -t ] || want=zynthian-ui-testing
	vm_ssh "set -e
		if ! grep -qxF '$repo' /etc/apk/repositories; then
			sudo wget -q -O /etc/apk/keys/nura-builds-ci.rsa.pub '$repo_key'
			echo '$repo' | sudo tee -a /etc/apk/repositories >/dev/null
		fi
		sudo apk update -q 2>&1 | grep -v 'Permanently redirected' || true
		sudo apk upgrade -q 2>&1 | grep -v 'Permanently redirected' || true
		if [ -n '$want' ] && ! apk info -e '$want' >/dev/null; then
			old=\$(apk info 2>/dev/null | grep -xE 'zynthian-ui(-vangelis|-tomita)?' | head -n 1)
			[ -z \"\$old\" ] || sudo apk del -q \"\$old\" >/dev/null
			sudo apk add -q '$want' 2>&1 | grep -v 'Permanently redirected' || true
		fi
		apk info -v 2>/dev/null | grep -E '^zynthian-ui'
		sudo systemctl restart tinydm"
	echo "upgraded; the UI restarts"
}

case $cmd in
	start) start_vm ;;
	upgrade) upgrade_vm "$@" ;;
	stop) stop_vm ;;
	status)
		if pid=$(vm_pid); then
			echo "running: PID $pid, directory $dir"
			connect_info
		else
			echo "not running (directory $dir)"
		fi ;;
	ssh)
		# shellcheck disable=SC2086
		if [ $# -eq 0 ]; then exec ssh $ssh_opts -t -p "$port" "$user@127.0.0.1"; else vm_ssh "$*"; fi ;;
	shot)
		f=${1:-zynthian-qt-vm.png}
		vm_ssh "$session_env grim -" > "$f"
		[ -s "$f" ] && echo "$f" ;;
	*) usage 1 ;;
esac
