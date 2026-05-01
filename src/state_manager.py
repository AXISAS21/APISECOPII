"""
State Manager — Sincroniza el estado del agente con un GitHub Gist privado.
Uso:
    python src/state_manager.py download   # antes de correr el agente
    python src/state_manager.py upload     # después de correr el agente
"""

import os
import sys
import json
import logging
from pathlib import Path
from datetime import datetime
import urllib.request
import urllib.error

log = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

GIST_TOKEN    = os.getenv("GIST_TOKEN", "")
GIST_ID       = os.getenv("GIST_ID", "")
GIST_FILENAME = os.getenv("STATE_GIST_FILENAME", "secop_state.json")
STATE_FILE    = Path("state/seen_ids.json")
GIST_API      = "https://api.github.com/gists"


def _headers() -> dict:
    return {
        "Authorization": f"Bearer {GIST_TOKEN}",
        "Accept": "application/vnd.github+json",
        "Content-Type": "application/json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _request(method: str, url: str, data: dict = None) -> dict:
    body = json.dumps(data).encode() if data else None
    req  = urllib.request.Request(url, data=body, headers=_headers(), method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        log.error(f"HTTP {e.code} en {url}: {body}")
        raise
    except Exception as e:
        log.error(f"Error en request {method} {url}: {e}")
        raise


def download():
    """Descarga el estado guardado en Gist al archivo local."""
    Path("state").mkdir(exist_ok=True)

    if not GIST_TOKEN:
        log.warning("GIST_TOKEN no configurado. Omitiendo descarga de estado.")
        return

    if not GIST_ID:
        log.info("GIST_ID no configurado. Se creará un Gist nuevo en la primera subida.")
        STATE_FILE.write_text(json.dumps({"ids": [], "updated_at": ""}), encoding="utf-8")
        return

    try:
        data = _request("GET", f"{GIST_API}/{GIST_ID}")
        files = data.get("files", {})
        if GIST_FILENAME in files:
            content = files[GIST_FILENAME].get("content", "{}")
            STATE_FILE.write_text(content, encoding="utf-8")
            parsed = json.loads(content)
            log.info(f"Estado descargado: {len(parsed.get('ids', []))} IDs previos.")
        else:
            log.warning(f"Archivo '{GIST_FILENAME}' no encontrado en Gist. Iniciando vacío.")
            STATE_FILE.write_text(json.dumps({"ids": [], "updated_at": ""}), encoding="utf-8")
    except Exception as e:
        log.error(f"No se pudo descargar estado: {e}. Iniciando con estado vacío.")
        STATE_FILE.write_text(json.dumps({"ids": [], "updated_at": ""}), encoding="utf-8")


def upload():
    """Sube el estado local al Gist. Crea el Gist si GIST_ID está vacío."""
    global GIST_ID

    if not GIST_TOKEN:
        log.warning("GIST_TOKEN no configurado. Omitiendo subida de estado.")
        return

    if not STATE_FILE.exists():
        log.warning("No existe state/seen_ids.json. Nada que subir.")
        return

    content = STATE_FILE.read_text(encoding="utf-8")

    payload = {
        "description": f"SECOP II Agent State — {datetime.utcnow().strftime('%Y-%m-%d')}",
        "public": False,
        "files": {GIST_FILENAME: {"content": content}},
    }

    try:
        if GIST_ID:
            _request("PATCH", f"{GIST_API}/{GIST_ID}", payload)
            log.info(f"Estado actualizado en Gist {GIST_ID}.")
        else:
            result = _request("POST", GIST_API, payload)
            new_id = result["id"]
            log.info(f"Gist creado. ID: {new_id}")
            log.info("IMPORTANTE: Guarda este ID como secret GIST_ID en GitHub.")
            log.info(f"→ https://gist.github.com/{new_id}")
            # Guardar el ID para esta ejecución
            Path("state/gist_id_nuevo.txt").write_text(new_id)
    except Exception as e:
        log.error(f"No se pudo subir estado: {e}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "download"
    if cmd == "download":
        download()
    elif cmd == "upload":
        upload()
    else:
        print(f"Uso: python state_manager.py [download|upload]")
        sys.exit(1)
