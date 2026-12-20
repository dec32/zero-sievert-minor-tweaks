python := if os() == "windows" { "python" } else { "python3" }

build:
    {{python}} tools/build.py

install: build
    {{python}} tools/install.py

uninstall:
    {{python}} tools/uninstall.py

test:
    {{python}} -m unittest discover -s tests -v
