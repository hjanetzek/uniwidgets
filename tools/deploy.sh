#!/bin/sh
usage_text='Install uniwidgets (the library, its declarations and the Tk widget shim) and the third-party
widgets on a zynthian (device or QEMU VM, Qt or Tk UI) for testing.

Usage: deploy.sh [-H HOST] [-u USER] [-P PORT] [-V] [-Z] [-x] [-n] [-k] [-- CONVERTER ARGS...]

  -H HOST -u USER  the device (default: UW_HOST, UW_USER from tools/deploy.env, else
                   root@zynthian.local); -P PORT another SSH port (UW_PORT)
  -V               the local VM of tools/vm/qt_vm.sh (user@127.0.0.1, its SSH port: UW_VM_PORT,
                   default 2222; -P after it for another)
  -Z               ZynthianOS defaults, ignoring deploy.env: root@zynthian.local (-H, -u, -P after
                   it override them; the VM of tools/vm/tk_vm.sh: -Z -H 127.0.0.1 -P 2272)

tools/deploy.env (not in git; copy tools/deploy.env.example) sets the default target: UW_HOST,
UW_USER, UW_PORT and UW_LAYOUT (auto, the default: detected on the device; xdg; zynthianos).
Options override it.
  -x               remove it all again: the bundles it wrote, the settings, the copy (also an old
                   zynwidgets or zynthian-widgets-qt install)
  -n               no RESTART_UI afterwards
  -k               keep the widget bundles already there (only update the library)

The layout is detected on the device: ZynthianOS when $ZYNTHIAN_CONFIG_DIR (default /zynthian/config)
holds zynthian_envars.sh (sourced for ZYNTHIAN_PLUGINS_DIR and LV2_PATH), else XDG paths in the
home directory (the zynthian Qt image, desktops):

                  xdg                                   ZynthianOS
  library (LIB)   ~/.local/share/uniwidgets             $ZYNTHIAN_PLUGINS_DIR/uniwidgets
  bundles         ~/.local/share/zynthian/plugins/      $ZYNTHIAN_PLUGINS_DIR/lv2-widgets
                  lv2-widgets
  settings (CFG)  ~/.config/zynthian/                   $ZYNTHIAN_CONFIG_DIR/
                  zynthian_custom_config.sh             zynthian_custom_config.sh

On the device, as the user zynthian runs as (no sudo; root on ZynthianOS):
  1. copies the library and the widget sources the converter needs (not the screenshots, docs and
     plugin sources) to LIB;
  2. runs tools/convert_widgets.py there: bundles for the plugins installed on the device (the
     declarations in declarations/ instead of the Tk widgets they replace), in the bundles
     directory (listed in LIB/installed-bundles.txt for -x; ZynthianOS: lv2.stamp touched);
  3. sets ZYNTHIAN_QT_WIDGET_SHIM (the Qt UI'"'"'s hook) and PYTHONPATH (uniwidgets for the
     declarations in the Tk UI) in CFG (marked lines, replaced on every run); on ZynthianOS also
     uniwidgets.pth in the Python (venv) site-packages, for launchers that skip CFG;
  4. restarts zynthian (CUIA RESTART_UI over OSC; it re-reads that file) and waits for it.
An install of the library under its old name (zynwidgets: ~/.local/share/zynwidgets or
$ZYNTHIAN_PLUGINS_DIR/zynwidgets, its settings lines and zynwidgets.pth) is replaced: its bundles,
directory, lines and .pth are removed. LIB also holds the zynwidgets alias package, for
declarations and hosts that still import the old name.
The Qt UI on the device needs a zynthian-ui with the hook (github.com/hjanetzek/zynthian-ui, main);
without it the setting does nothing. The Tk UI needs nothing
else: a declaration is a normal zyngui:widget module.

Licensing: dmtry3'"'"'s UI Synths have no licence. Copying them to your own device for testing is
fine; they never go into this repository or a package.'
set -eu
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/.." && pwd)

UW_HOST=zynthian.local UW_USER=root UW_PORT= UW_LAYOUT=auto
ZW_HOST= ZW_USER= ZW_PORT= ZW_LAYOUT=
# shellcheck disable=SC1091
[ -f "$here/deploy.env" ] && . "$here/deploy.env"
# (ZW_*: the old names, in a deploy.env from before the rename to uniwidgets)
host=${ZW_HOST:-$UW_HOST} user=${ZW_USER:-$UW_USER} port=${ZW_PORT:-$UW_PORT} zlayout=${ZW_LAYOUT:-$UW_LAYOUT}
remove=0 restart=1 keep=0
ssh_opts="-o BatchMode=yes -o ConnectTimeout=10"
while getopts H:u:P:VZxnkh opt; do
	case $opt in
		H) host=$OPTARG ;;
		u) user=$OPTARG ;;
		P) port=$OPTARG ;;
		V) host=127.0.0.1 user=user port=${UW_VM_PORT:-${ZW_VM_PORT:-2222}} zlayout=auto ;;
		Z) host=zynthian.local user=root port= zlayout=auto ;;
		x) remove=1 ;;
		n) restart=0 ;;
		k) keep=1 ;;
		h) printf '%s\n' "$usage_text"; exit 0 ;;
		*) printf '%s\n' "$usage_text"; exit 1 ;;
	esac
done
shift $((OPTIND - 1))
# (nura: the old name of xdg)
case $zlayout in nura) zlayout=xdg ;; auto|xdg|zynthianos) ;; *) echo "UW_LAYOUT: auto, xdg or zynthianos, not $zlayout" >&2; exit 1 ;; esac
# a local VM (-V, or -H 127.0.0.1 -P PORT): its host key changes with every rebuild
[ "$host" = 127.0.0.1 ] && ssh_opts="$ssh_opts -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"
[ "${1:-}" = "--" ] && shift
conv_args="$*"

# shellcheck disable=SC2086
dev() { ssh $ssh_opts ${port:+-p "$port"} "$user@$host" "$@"; }

# On the device: the layout (ZynthianOS or XDG) -> $dest (library), $w (bundles), $cfg, $stamp;
# $old: the library's directories of earlier deploys (zynwidgets: the name before uniwidgets,
# zynthian-widgets-qt: the one before that), $oldpth: the old name's .pth
layout='
zc=${ZYNTHIAN_CONFIG_DIR:-/zynthian/config} zl='"$zlayout"'
[ "$zl" = auto ] && { [ -f "$zc/zynthian_envars.sh" ] && zl=zynthianos || zl=xdg; }
if [ "$zl" = zynthianos ]; then
	set +eu; [ -f "$zc/zynthian_envars.sh" ] && . "$zc/zynthian_envars.sh" >/dev/null 2>&1; set -eu
	zp=${ZYNTHIAN_PLUGINS_DIR:-/zynthian/zynthian-plugins}
	dest=$zp/uniwidgets w=$zp/lv2-widgets cfg=$zc/zynthian_custom_config.sh stamp=$zc/lv2.stamp
	old="$zp/zynwidgets $HOME/.local/share/zynthian-widgets-qt"
	# uniwidgets.pth in the venv: not every launcher sources the custom config (the x86_64
	# "virtual zynthian" service starts zynthian_main.py directly)
	pth=$(python3 -c "import sysconfig; print(sysconfig.get_paths()[\"purelib\"])" 2>/dev/null || true)
	oldpth=${pth:+$pth/zynwidgets.pth} pth=${pth:+$pth/uniwidgets.pth}
	case ":${LV2_PATH:-}:" in *":$w:"*) ;; *) echo "warning: LV2_PATH does not contain $w";; esac
else
	dest=$HOME/.local/share/uniwidgets w=$HOME/.local/share/zynthian/plugins/lv2-widgets
	cfg=$HOME/.config/zynthian/zynthian_custom_config.sh stamp= pth= oldpth=
	old="$HOME/.local/share/zynwidgets $HOME/.local/share/zynthian-widgets-qt"
fi'
mark='# uniwidgets tools/deploy.sh'
# (written with printf on the device: %s = $dest)
cfglines='export ZYNTHIAN_QT_WIDGET_SHIM="%s"  '"$mark"'\nexport PYTHONPATH="%s${PYTHONPATH:+:$PYTHONPATH}"  '"$mark"'\n'
# the settings lines of this script (and of its old names: zynwidgets, zynthian-widgets-qt)
cfgclean='/ZYNTHIAN_QT_WIDGET_SHIM=/d; /# uniwidgets tools\/deploy.sh$/d; /# zynwidgets tools\/deploy.sh$/d'

# On the device: remove the bundles a previous run wrote (only those: listed and generated by us)
remove_bundles='
for o in "$dest" $old; do
	if [ -s "$o/installed-bundles.txt" ]; then
		while read -r b; do
			case $b in */lv2-widgets/*-zyngui.lv2) [ -d "$b" ] && rm -rf "$b" ;; esac
		done < "$o/installed-bundles.txt"
		echo "removed $(wc -l < "$o/installed-bundles.txt") widget bundles"
		[ -d "$w" ] && touch "$w"
		[ -z "$stamp" ] || touch "$stamp"
	fi
done'

# Restart zynthian: RESTART_UI over OSC, then wait for a new process (zynthian-ui'"'"'s launcher
# starts it again inside the running session)
restart_ui='
pid() { pgrep -n -f "^(/usr/bin/)?python3 [^ ]*zynthian_(qt_)?main.py"; }
old=$(pid || true)
if [ -z "$old" ]; then echo "zynthian is not running: start it yourself"; exit 0; fi
if command -v oscsend >/dev/null; then oscsend localhost 1370 /CUIA/RESTART_UI
else python3 -c "import liblo; liblo.send(1370, \"/CUIA/RESTART_UI\")" 2>/dev/null || \
	PYTHONPATH=/usr/share/zynthian/python python3 -c "import pyliblo3 as liblo; liblo.send(1370, \"/CUIA/RESTART_UI\")"; fi
i=0; while [ $i -lt 600 ]; do new=$(pid || true); [ -n "$new" ] && [ "$new" != "$old" ] && break; sleep 0.1; i=$((i + 1)); done
if [ -n "${new:-}" ] && [ "$new" != "$old" ]; then echo "zynthian restarted: PID $old -> $new"
else echo "zynthian did not restart (busy?): send RESTART_UI again or restart the session"; fi'

if [ $remove = 1 ]; then
	dev "set -eu; $layout
$remove_bundles
[ -f \"\$cfg\" ] && sed -i '$cfgclean' \"\$cfg\" && echo \"settings removed from \$cfg\"
[ -f \"\$cfg\" ] && [ ! -s \"\$cfg\" ] && rm -f \"\$cfg\" && echo \"removed the empty \$cfg\"
for p in \"\$pth\" \"\$oldpth\"; do [ -n \"\$p\" ] && [ -f \"\$p\" ] && rm -f \"\$p\" && echo \"removed \$p\"; done
for o in \"\$dest\" \$old; do [ -d \"\$o\" ] && rm -rf \"\$o\" && echo \"removed \$o\"; done; true"
	[ $restart = 1 ] && dev "$restart_ui"
	exit 0
fi

# What the converter needs of the submodules: the widget modules, Eka's TTL (URIs) and licences,
# the KR-106 bundle. Paths relative to the repository; tar keeps the layout.
list=$(mktemp)
trap 'rm -f "$list"' EXIT
(
	cd "$root"
	find uniwidgets zynwidgets tools declarations -type f ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name deploy.env
	echo README.md
	find widgets/dmtry3 -maxdepth 1 -name 'zynthian_widget_*.py'
	find widgets/eka -maxdepth 1 -name LICENSE
	find widgets/eka/plugins \( -path '*/ui/zynthian_widget_*.py' -o -path '*/widget/zynthian_widget_*.py' \
		-o -path '*/lv2/*.ttl' -o -name LICENSE \) -type f
	find widgets/nicolaz71 -path '*zyngui.lv2/*' -type f
) > "$list"
echo "copying $(wc -l < "$list") files to $user@$host"
(cd "$root" && tar -czf - -T "$list") | dev "set -eu; $layout
d=\$dest; echo \"library: \$d\"
if [ $keep = 0 ]; then $remove_bundles
fi
keepl=; for o in \"\$d\" \$old; do [ -s \"\$o/installed-bundles.txt\" ] && keepl=\$(cat \"\$o/installed-bundles.txt\") && break; done
rm -rf \"\$d\"; mkdir -p \"\$d\"; tar -xzf - -C \"\$d\"
for o in \$old; do [ -d \"\$o\" ] && rm -rf \"\$o\" && echo \"removed the old library \$o\"; done
[ -n \"\$oldpth\" ] && [ -f \"\$oldpth\" ] && rm -f \"\$oldpth\" && echo \"removed \$oldpth\"
[ -z \"\$keepl\" ] || printf '%s\\n' \"\$keepl\" > \"\$d/installed-bundles.txt\"
cd \"\$d\"
out=\$w
if [ $keep = 0 ]; then
	python3 tools/convert_widgets.py -o \"\$out\" $conv_args > convert.log 2>&1 || { cat convert.log; exit 1; }
	sed -n 's/^wrote \\([^ ]*\\) .*/\\1/p' convert.log > installed-bundles.txt
	echo \"converter: \$(grep -c '^wrote' convert.log) bundles in \$out, \$(grep -c '^skipped' convert.log) skipped:\"
	grep '^skipped' convert.log | sed 's/^/  /' || true
	[ -z \"\$stamp\" ] || ! grep -q '^wrote' convert.log || touch \"\$stamp\"
fi
mkdir -p \"\$(dirname \"\$cfg\")\"; touch \"\$cfg\"
sed -i '$cfgclean' \"\$cfg\"
printf '$cfglines' \"\$d\" \"\$d\" >> \"\$cfg\"
[ -z \"\$pth\" ] || { printf '%s\\n' \"\$d\" > \"\$pth\"; echo \"uniwidgets on Python's path: \$pth\"; }
echo \"set ZYNTHIAN_QT_WIDGET_SHIM and PYTHONPATH in \$cfg\""
[ $restart = 1 ] && dev "$restart_ui"
echo "done. Off again: $0 -H $host -u $user${port:+ -P $port} -x"
