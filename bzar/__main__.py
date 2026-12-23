"""Point d'entrée : python -m bzar (CLI JSON-RPC 2.0 sur stdin/stdout)."""
from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
