.PHONY: test deb rpm appimage clean

test:
	python3 -m pytest -q

deb:
	sh packaging/build-deb.sh

rpm:
	sh packaging/build-rpm.sh

appimage:
	sh packaging/build-appimage.sh

clean:
	rm -rf build dist pkg_root .pytest_cache
