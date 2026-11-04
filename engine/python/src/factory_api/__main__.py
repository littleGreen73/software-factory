import argparse
from pathlib import Path

import uvicorn

from .app import create_app


def main():
    parser = argparse.ArgumentParser(description="API nativa experimental; no sustituye produccion")
    parser.add_argument("--experimental", action="store_true")
    parser.add_argument("--engine", type=Path, default=Path(__file__).resolve().parents[3])
    parser.add_argument("--registry", type=Path)
    parser.add_argument("--projects-root", type=Path, help="Carpeta de altas; por defecto factory-projects junto al checkout")
    parser.add_argument("--port", type=int, default=5680)
    args = parser.parse_args()
    if not args.experimental:
        parser.error("P4 en desarrollo: requiere --experimental, no habilitar Engine=py")
    app = create_app(args.engine, args.registry, port=args.port, projects_root=args.projects_root)
    uvicorn.run(app, host="127.0.0.1", port=args.port, workers=1, access_log=False,
                proxy_headers=False)


if __name__ == "__main__":
    main()
