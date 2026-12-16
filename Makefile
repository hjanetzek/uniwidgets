# Build, install and check uniwidgets (README.md, "Installing / packaging").
#
#   make                                     the wheel (dist/), no network: build --no-isolation
#   make install DESTDIR=$pkgdir PREFIX=/usr the wheel's files (installer), the declarations as LV2
#                                            widget bundles, the licence
#   make check                               uw-check on every declaration against its test TTL, and
#                                            the tests (pytest; Qt tests skip without PySide6). No display.
#
# Python parts: python -m build / python -m installer (Debian, Alpine and Arch package Python that
# way). A wheel can't put files into $(PREFIX)/lib/lv2, so the bundles and the licence are copied here.

PREFIX ?= /usr/local
DESTDIR ?=
PYTHON ?= python3
LV2DIR ?= $(PREFIX)/lib/lv2
LICENSEDIR ?= $(PREFIX)/share/licenses/uniwidgets

VERSION := $(shell sed -n 's/^__version__ = "\(.*\)"/\1/p' uniwidgets/__init__.py)
WHEEL := dist/uniwidgets-$(VERSION)-py3-none-any.whl
# eDrumSynth's widget ships in its own plugin bundle (mdt-lv2 lxrdrums/zyngui, URI .../edrumsynth#zyngui):
# its declaration stays here as an example and test fixture, but isn't installed
DECLS := $(filter-out declarations/edrumsynth-zyngui.lv2,$(wildcard declarations/*-zyngui.lv2))

all: $(WHEEL)

$(WHEEL): pyproject.toml $(shell find uniwidgets -type f ! -path '*/__pycache__/*' ! -name '*.pyc')
	$(PYTHON) -m build --wheel --no-isolation --outdir dist .

install: $(WHEEL)
	$(PYTHON) -m installer $(if $(DESTDIR),--destdir="$(DESTDIR)") --prefix="$(PREFIX)" $(WHEEL)
	for b in $(DECLS); do \
		d="$(DESTDIR)$(LV2DIR)/$${b##*/}"; \
		find "$$b" -type f ! -path '*/__pycache__/*' ! -name '*.pyc' ! -name 'test_*.py' | while read -r f; do \
			install -Dm644 "$$f" "$$d/$${f#$$b/}"; \
		done; \
	done
	install -Dm644 LICENSE "$(DESTDIR)$(LICENSEDIR)/LICENSE"

# The test TTL of a declaration bundle: tests/data/<name>.ttl, <name>_dsp.ttl or amyx/<name>.ttl
check:
	@set -e; for b in $(DECLS); do \
		n=$${b##*/}; n=$${n%-zyngui.lv2}; ttl=; \
		for t in tests/data/$$n.ttl tests/data/$${n}_dsp.ttl tests/data/amyx/$$n.ttl; do \
			[ -f "$$t" ] && ttl=$$t && break; \
		done; \
		echo "uw-check $$b $${ttl:+--ttl $$ttl}"; \
		PYTHONPATH=. $(PYTHON) -m uniwidgets.check -q "$$b" $${ttl:+--ttl "$$ttl"}; \
	done
	QT_QPA_PLATFORM=offscreen $(PYTHON) -m pytest -q tests

clean:
	rm -rf build dist uniwidgets.egg-info

.PHONY: all install check clean
