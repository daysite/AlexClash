"""
Uploads MODEL_KEY to Prime Auth as a PRIVATE (is_secret=1) server variable, via the
admin API using your master Bearer token. Run AFTER tools/encrypt_models.py.

The panel's "Private" toggle currently does not persist is_secret, so always use this
uploader (it sets is_secret=1 explicitly) instead of creating MODEL_KEY by hand.

Usage (PowerShell):
    $env:PRIME_AUTH_TOKEN = "<TOKEN_MAESTRO_BEARER>"
    py -3 tools\\set_model_key.py                       # reads model_key.b64
    py -3 tools\\set_model_key.py --value <base64>      # or pass the key directly
    py -3 tools\\set_model_key.py --token <bearer>      # or pass the token directly

The key value is never printed and never leaves your machine except to YOUR server.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BASE = os.environ.get("PRIME_AUTH_URL", "http://50.6.195.126:8000")
APP_NAME = "clash royale"
VAR_NAME = "MODEL_KEY"


def _req(method: str, path: str, token: str, body: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{BASE.rstrip('/')}{path}", data=data, method=method,
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as r:
            raw = r.read().decode()
            return r.status, (json.loads(raw) if raw else {})
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {"detail": raw}
    except urllib.error.URLError as e:
        raise SystemExit(f"No se pudo contactar el servidor: {e}")


def main() -> int:
    repo = Path(__file__).resolve().parents[1]
    ap = argparse.ArgumentParser()
    ap.add_argument("--token", default=os.environ.get("PRIME_AUTH_TOKEN"))
    ap.add_argument("--value", default=None, help="base64 de la clave; por defecto lee model_key.b64")
    ap.add_argument("--app-id", type=int, default=None)
    args = ap.parse_args()

    if not args.token:
        raise SystemExit("Falta el token admin. Usa $env:PRIME_AUTH_TOKEN o --token.")

    value = args.value
    if not value:
        kf = repo / "model_key.b64"
        if not kf.exists():
            raise SystemExit("No hay model_key.b64; corre encrypt_models.py o pasa --value.")
        value = kf.read_text(encoding="utf-8").strip()
    if not value:
        raise SystemExit("Clave vacía.")

    # resolve app id
    app_id = args.app_id
    if app_id is None:
        st, apps = _req("GET", "/api/v1/admin/apps", args.token)
        if st != 200:
            raise SystemExit(f"No pude listar apps (HTTP {st}): {apps}")
        rows = apps if isinstance(apps, list) else apps.get("apps", apps.get("data", []))
        match = [a for a in rows if str(a.get("name", "")).lower() == APP_NAME]
        if not match:
            raise SystemExit(f"No encontré la app '{APP_NAME}'. Pasa --app-id.")
        app_id = match[0]["id"]

    # delete existing MODEL_KEY (so is_secret is set correctly on recreate)
    st, variables = _req("GET", f"/api/v1/admin/variables?app_id={app_id}", args.token)
    rows = variables if isinstance(variables, list) else variables.get("variables", variables.get("data", []))
    for v in rows or []:
        if str(v.get("var_name")) == VAR_NAME:
            _req("DELETE", f"/api/v1/admin/variables/{v['id']}", args.token)
            print(f"[info] MODEL_KEY previa borrada (id {v['id']}).")

    # create as PRIVATE
    st, resp = _req("POST", "/api/v1/admin/variables", args.token, {
        "app_id": app_id, "var_name": VAR_NAME, "var_value": value, "is_secret": 1,
    })
    if st in (200, 201):
        print(f"[OK] MODEL_KEY subida como PRIVADA a la app {app_id}.")
        return 0
    raise SystemExit(f"Error al crear MODEL_KEY (HTTP {st}): {resp}")


if __name__ == "__main__":
    sys.exit(main())
