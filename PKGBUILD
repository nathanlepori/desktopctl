# Maintainer: local package
#
# The source is a local release tarball (desktopctl-0.1.0.tar.gz) so that
# `makepkg -si` works without network access. After changing the code,
# regenerate the tarball and update the checksum:
#
#   tar -czf desktopctl-0.1.0.tar.gz \
#       --exclude='__pycache__' --exclude='*.pyc' \
#       --transform='s|^|desktopctl-0.1.0/|' \
#       pyproject.toml README.md LICENSE desktopctl tests
#   updpkgsums
#
# (or `makepkg -g >> PKGBUILD` to print the new sha256sums).

pkgname=desktopctl
pkgver=0.1.0
pkgrel=1
pkgdesc='Override XDG desktop entries with systemd-style drop-ins'
arch=('any')
license=('GPL-3.0-only')
depends=('python')
makedepends=('python-build' 'python-installer' 'python-setuptools' 'python-wheel')
optdepends=('desktop-file-utils: refresh the desktop database after changes')
source=("$pkgname-$pkgver.tar.gz")
sha256sums=('6f6f807082b9bdc3dc33f33a2cd0fae271c9ec9164d3fcb5802320189186abea')

build() {
  cd "$pkgname-$pkgver"
  /usr/bin/python -m build --wheel --no-isolation
}

check() {
  cd "$pkgname-$pkgver"
  /usr/bin/python -m unittest discover -s tests -t .
}

package() {
  cd "$pkgname-$pkgver"
  /usr/bin/python -m installer --destdir="$pkgdir" dist/*.whl
  install -Dm644 README.md "$pkgdir/usr/share/doc/$pkgname/README.md"
  install -Dm644 LICENSE "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
}
