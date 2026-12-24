#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SYNC_SCRIPT="${SCRIPT_DIR}/sync_apple_podcasts.py"
PLIST_TEMPLATE="${SCRIPT_DIR}/com.itera.apple-podcasts-sync.plist.example"

CONFIG_DIR="${HOME}/.config/itera-podcast-sync"
CONFIG_FILE="${CONFIG_DIR}/config.env"
LAUNCH_AGENTS_DIR="${HOME}/Library/LaunchAgents"
LOGS_DIR="${HOME}/Library/Logs"
PLIST_LABEL="com.itera.apple-podcasts-sync"
PLIST_DEST="${LAUNCH_AGENTS_DIR}/${PLIST_LABEL}.plist"

find_python() {
    if [[ -n "${PYTHON_BIN:-}" ]]; then
        if [[ -x "${PYTHON_BIN}" ]]; then
            echo "${PYTHON_BIN}"
            return 0
        fi
        echo "Errore: PYTHON_BIN='${PYTHON_BIN}' non è eseguibile." >&2
        return 1
    fi

    local candidates=(
        /opt/homebrew/bin/python3.13
        /opt/homebrew/bin/python3.12
        /opt/homebrew/bin/python3.11
        /opt/homebrew/bin/python3
        /usr/local/bin/python3.13
        /usr/local/bin/python3.12
        /usr/local/bin/python3.11
        /usr/local/bin/python3
    )

    local cmd_py
    if cmd_py="$(command -v python3 2>/dev/null || true)"; then
        if [[ -n "${cmd_py}" ]]; then
            candidates+=("${cmd_py}")
        fi
    fi

    # Prefer Python 3.11+
    for py in "${candidates[@]}"; do
        if [[ -x "${py}" ]]; then
            if "${py}" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' 2>/dev/null; then
                echo "${py}"
                return 0
            fi
        fi
    done

    # Fallback to any available python3
    for py in "${candidates[@]}"; do
        if [[ -x "${py}" ]]; then
            echo "Avviso: Python 3.11+ non trovato; uso ${py}." >&2
            echo "${py}"
            return 0
        fi
    done

    echo "Errore: nessun interprete python3 trovato." >&2
    return 1
}

if [[ ! -f "${SYNC_SCRIPT}" ]]; then
    echo "Errore: script non trovato in ${SYNC_SCRIPT}" >&2
    exit 1
fi

if [[ ! -f "${PLIST_TEMPLATE}" ]]; then
    echo "Errore: template plist non trovato in ${PLIST_TEMPLATE}" >&2
    exit 1
fi

PYTHON_EXEC="$(find_python)"
echo "Uso Python: ${PYTHON_EXEC}"

mkdir -p "${CONFIG_DIR}" "${LAUNCH_AGENTS_DIR}" "${LOGS_DIR}"
chmod 700 "${CONFIG_DIR}"

if [[ ! -f "${CONFIG_FILE}" ]]; then
    cat > "${CONFIG_FILE}" <<'EOF'
# Configurazione Itera Apple Podcasts Sync Agent
# Genera il token da Itera -> /settings -> Integrazioni Podcast
ITERA_SYNC_URL=https://YOUR_ITERA_BACKEND/api/v1/integrations/podcasts/apple/sync
ITERA_PODCAST_WEBHOOK_TOKEN=REPLACE_WITH_YOUR_WEBHOOK_TOKEN

# Opzionale: attiva la sincronizzazione Spotify sull'ultimo batch (true/false)
ITERA_TRIGGER_SPOTIFY=false

# Opzionale: percorso personalizzato di MTLibrary.sqlite
# APPLE_PODCASTS_DB_PATH=~/Library/Group Containers/243LU875E5.groups.com.apple.podcasts/Documents/MTLibrary.sqlite
EOF
    chmod 600 "${CONFIG_FILE}"
    echo "Creato file di configurazione: ${CONFIG_FILE} (chmod 600)"
    echo "IMPORTANTE: modifica ${CONFIG_FILE} inserendo ITERA_SYNC_URL e ITERA_PODCAST_WEBHOOK_TOKEN."
else
    chmod 600 "${CONFIG_FILE}"
    echo "File di configurazione esistente mantenuto: ${CONFIG_FILE} (chmod 600)"
fi

"${PYTHON_EXEC}" - "${PLIST_TEMPLATE}" "${PLIST_DEST}" "${PYTHON_EXEC}" "${SYNC_SCRIPT}" "${HOME}" <<'PYEOF'
import sys
from pathlib import Path
from xml.sax.saxutils import escape

template_path, dest_path, py_bin, sync_script, home_dir = sys.argv[1:6]
content = Path(template_path).read_text(encoding="utf-8")
rendered = (
    content.replace("__PYTHON_BIN__", escape(py_bin))
    .replace("__SYNC_SCRIPT__", escape(sync_script))
    .replace("__HOME__", escape(home_dir))
)
Path(dest_path).write_text(rendered, encoding="utf-8")
PYEOF

if command -v plutil >/dev/null 2>&1; then
    plutil -lint "${PLIST_DEST}"
fi

GUI_DOMAIN="gui/$(id -u)"
launchctl bootout "${GUI_DOMAIN}" "${PLIST_DEST}" 2>/dev/null || launchctl unload "${PLIST_DEST}" 2>/dev/null || true
if ! launchctl bootstrap "${GUI_DOMAIN}" "${PLIST_DEST}" 2>/dev/null; then
    launchctl load "${PLIST_DEST}"
fi

echo ""
echo "Agente launchd installato e caricato: ${PLIST_DEST}"
echo "  - Intervallo: ogni 2 ore (7200s) + avvio al login (RunAtLoad)"
echo "  - Log stdout: ${LOGS_DIR}/itera-podcast-sync.log"
echo "  - Log stderr: ${LOGS_DIR}/itera-podcast-sync.err.log"
echo ""
echo "Prossimi passi:"
echo "  1. Verifica/compila ${CONFIG_FILE}"
echo "  2. Testa manualmente: ${PYTHON_EXEC} \"${SYNC_SCRIPT}\" --dry-run"
echo "  3. Se ricevi PermissionError, concedi 'Accesso completo al disco' (Full Disk Access) a:"
echo "     ${PYTHON_EXEC}"
echo "     (Impostazioni di Sistema -> Privacy e sicurezza -> Accesso completo al disco)"
