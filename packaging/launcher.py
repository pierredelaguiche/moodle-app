import sys

from moodle_app.cli import main

if __name__ == "__main__":
    main(sys.argv[1:] or ["serve"])
