import sys

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

from studyhall.cli import main

if __name__ == "__main__":
    main(sys.argv[1:] or ["serve"])
