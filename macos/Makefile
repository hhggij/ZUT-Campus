.PHONY: runtime test dmg

runtime:
	/usr/bin/swiftc -parse-as-library UsageNotice.swift Appearance.swift CampusUI.swift -o CampusUI -target arm64-apple-macos13.0 -framework AppKit -framework QuartzCore -framework CryptoKit -module-cache-path /tmp/zut-swift-module-cache
	/usr/bin/codesign --force --sign - CampusUI

test: runtime
	/usr/bin/python3 -m unittest discover -s . -p 'test_*.py'

dmg:
	/usr/bin/python3 packaging/build_dmg.py
