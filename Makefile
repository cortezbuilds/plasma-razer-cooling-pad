.PHONY: test check package preview install install-sensor
PYTHON ?= python3
QMLLINT ?= $(shell qmake6 -query QT_INSTALL_BINS)/qmllint
ARCHIVE = dist/plasma-razer-cooling-pad.plasmoid
UNIT = $(HOME)/.config/systemd/user/blade-pad.service

test:
	$(PYTHON) -B -m unittest discover -s tests -v

check: test
	$(QMLLINT) -W 0 package/contents/ui/*.qml
	shellcheck tools/razer-pad

package:
	$(PYTHON) -IB tools/package.py

preview:
	mkdir -p dist
	QT_QPA_PLATFORM=offscreen QT_QPA_PLATFORMTHEME=kde QT_QUICK_BACKEND=software $(PYTHON) -IB tools/preview.py dist/dashboard.png

install: package
	kpackagetool6 -t Plasma/Applet -i "$(ARCHIVE)"
	install -Dm755 tools/razer-pad "$(HOME)/.local/bin/razer-pad"

# Only for the per-user widget installation in the default XDG directories.
install-sensor:
	test -f "$(HOME)/.local/share/plasma/plasmoids/com.cortezbuilds.razercoolingpad/contents/code/throttle.py"
	test ! -e "$(UNIT)" && test ! -L "$(UNIT)"
	install -d "$(dir $(UNIT))"
	sed 's|/usr/share/plasma/|%h/.local/share/plasma/|' packaging/blade-pad.service > "$(UNIT)"
	systemctl --user daemon-reload
