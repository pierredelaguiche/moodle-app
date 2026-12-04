import sys

from studyhall.cli import main

if __name__ == "__main__":
    main(sys.argv[1:] or ["serve"])
