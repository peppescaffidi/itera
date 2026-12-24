# Apple Podcasts Sync Agent per macOS (Itera)

Agente locale leggero e **senza dipendenze esterne** (solo libreria standard Python 3.11+) che legge in sola lettura il database Core Data di Apple Podcasts sul tuo Mac (`MTLibrary.sqlite`) e sincronizza gli episodi completati o in ascolto con **Itera**.

Per non bloccare o corrompere il database attivo di Apple Podcasts, lo script copia prima `MTLibrary.sqlite` (insieme agli eventuali file `-wal` e `-shm`) in una directory temporanea e apre la copia con `mode=ro`.

---

## 1. Genera il Webhook Token in Itera

1. Apri **Itera** e vai nella pagina `/settings`.
2. Nella sezione **Integrazioni Podcast → Apple Podcasts**, genera un nuovo **Webhook Token**.
3. Copia l'URL di sincronizzazione (`https://<tuo-backend>/api/v1/integrations/podcasts/apple/sync`) e il token appena generato.

---

## 2. Configura e testa con `--dry-run`

Prima di inviare dati al server, testa l'estrazione locale in modalità simulazione (non esegue richieste HTTP e non aggiorna lo stato incrementale):

```bash
python3 scripts/apple_podcasts_sync/sync_apple_podcasts.py --dry-run
```

Se il terminale non ha ancora accesso al container di Apple Podcasts, vedrai un errore di permessi con le istruzioni per **Accesso completo al disco** (vedi sezione 3).

### Configurazione manuale (`~/.config/itera-podcast-sync/config.env`)

```env
ITERA_SYNC_URL=https://<tuo-backend>/api/v1/integrations/podcasts/apple/sync
ITERA_PODCAST_WEBHOOK_TOKEN=<il-tuo-token>
ITERA_TRIGGER_SPOTIFY=false
```

### Flag CLI principali

- `--dry-run`: stampa il riepilogo di show ed episodi estratti senza chiamate HTTP e senza salvare il watermark.
- `--full`: ignora il watermark incrementale e invia tutti gli episodi nel periodo `--lookback-days`.
- `--lookback-days N`: finestra temporale in giorni (default `365`, `0` = illimitato).
- `--batch-size N`: episodi per richiesta HTTP (default `200`, massimo `500`).
- `--trigger-spotify`: imposta `trigger_spotify_sync: true` sull'ultimo batch.
- `--db-path`, `--state-file`, `--env-file`: percorsi personalizzati.

---

## 3. Installa l'agente automatico `launchd`

Lo script di installazione crea `~/.config/itera-podcast-sync/config.env` (se assente, con permessi `600`), genera `~/Library/LaunchAgents/com.itera.apple-podcasts-sync.plist` con i percorsi reali del tuo Mac e attiva il job ogni **2 ore** (7200s) più all'avvio:

```bash
./scripts/apple_podcasts_sync/install_launchd.sh
```

Dopo l'installazione:

1. Modifica `~/.config/itera-podcast-sync/config.env` inserendo `ITERA_SYNC_URL` e `ITERA_PODCAST_WEBHOOK_TOKEN`.
2. Esegui una prima sincronizzazione completa manuale se vuoi importare lo storico recente:
   ```bash
   python3 scripts/apple_podcasts_sync/sync_apple_podcasts.py --full
   ```

### Nota su macOS Full Disk Access (Accesso completo al disco)

Apple Podcasts memorizza il database in `~/Library/Group Containers/243LU875E5.groups.com.apple.podcasts/Documents/MTLibrary.sqlite`, una cartella protetta da macOS TCC.

Se ricevi `PermissionError` (`Operation not permitted`):

1. Apri **Impostazioni di Sistema → Privacy e sicurezza → Accesso completo al disco** (*Full Disk Access*).
2. Abilita il tuo **Terminale** (es. Terminal / iTerm2) per i comandi manuali.
3. Per l'esecuzione automatica tramite `launchd`, aggiungi con il pulsante `+` il **binario Python** effettivamente usato dal plist (es. `/opt/homebrew/bin/python3.12` o il percorso stampato da `install_launchd.sh`, risolvendo eventuali symlink se necessario).

### Verifica log e gestione del servizio

- Output standard: `~/Library/Logs/itera-podcast-sync.log`
- Errori: `~/Library/Logs/itera-podcast-sync.err.log`
- Stato incrementale (watermark): `~/.config/itera-podcast-sync/state.json`
- Avvio manuale immediato tramite `launchd`:
  ```bash
  launchctl kickstart -k gui/$(id -u)/com.itera.apple-podcasts-sync
  ```
- Disinstallazione:
  ```bash
  launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.itera.apple-podcasts-sync.plist
  rm -f ~/Library/LaunchAgents/com.itera.apple-podcasts-sync.plist
  ```
