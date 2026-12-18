# Build in the root of a reviewed local checkout with makepkg -si.
pkgname=plasma-razer-cooling-pad
pkgver=1.0.2
pkgrel=1
pkgdesc='Quiet stepped fan profiles and thermal telemetry for the Razer Laptop Cooling Pad'
arch=('x86_64')
url="https://github.com/cortezbuilds/$pkgname"
license=('MIT')
depends=('python>=3.11' 'plasma-desktop' 'plasma5support' 'kirigami' 'coolercontrold>=5.1.1')
optdepends=('coolercontrol: graphical daemon and plugin setup' 'nvidia-utils: optional GPU thermal counters')
options=('!strip' '!debug')
source=()

build() {
    cd "$startdir"
    python3 -IB tools/package.py
}

check() {
    cd "$startdir"
    python3 -B -m unittest discover -s tests
}

package() {
    cd "$startdir"
    local widget="$pkgdir/usr/share/plasma/plasmoids/com.cortezbuilds.razercoolingpad"
    install -d "$widget"
    bsdtar --no-same-owner -xf "dist/$pkgname.plasmoid" -C "$widget"
    install -Dm755 tools/razer-pad "$pkgdir/usr/bin/razer-pad"
    install -Dm644 packaging/blade-pad.service "$pkgdir/usr/lib/systemd/user/blade-pad.service"
    install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
    install -Dm644 README.md "$pkgdir/usr/share/doc/$pkgname/README.md"
    install -Dm644 docs/bridge.md "$pkgdir/usr/share/doc/$pkgname/docs/bridge.md"
    install -Dm644 docs/dashboard.png "$pkgdir/usr/share/doc/$pkgname/docs/dashboard.png"
    install -Dm644 bridge/{device.json,razer_pad.py,71-coolercontrol-razer-pad.rules} -t "$pkgdir/usr/share/doc/$pkgname/bridge/"
}
