"""Conectori către sursele oficiale de date pentru Dunăre.

Fiecare conector returnează dict-uri JSON-serializabile și trece printr-un
cache SQLite cu TTL, ca să nu lovim serverele oficiale la fiecare refresh.
Doar biblioteca standard — fără dependențe externe.
"""

import base64
import hashlib
import json
import html as html_lib
import ipaddress
import os
import re
import socket
import sqlite3
import ssl
import struct
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import unicodedata
import zlib
from datetime import date, datetime, timedelta, timezone
from statistics import median
from zoneinfo import ZoneInfo

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "cache.db")
USER_AGENT = "Mozilla/5.0 (X11; Linux x86_64) DanubeMonitor/1.0 (uz personal, date oficiale)"

_db_lock = threading.Lock()
# single-flight: o singură reîmprospătare per cheie, oricâte cereri simultane
_inflight_lock = threading.Lock()
_inflight = {}          # cheie -> [lacăt, nr. așteptători] (se golește singur)
_last_fail = {}         # cheie -> moment ultimului eșec (evită N reîncercări)
FAIL_BACKOFF_S = 60
_background_refresh_lock = threading.Lock()
_background_refreshing = set()

# ---------------------------------------------------------------- cache ----

def _db():
    conn = sqlite3.connect(DB_PATH, timeout=30)
    # Cache-ul poate conține răspunsuri obținute cu credențiale de operator.
    # Chiar dacă payloadurile publice sunt igienizate, fișierul local nu trebuie
    # să fie lizibil de alți utilizatori ai serverului.
    # WAL în loc de jurnalul „delete": acesta din urmă crea cache.db-journal cu
    # umask-ul procesului (de regulă 0644), purtând exact conținutul pe care
    # chmod-ul de mai jos îl protejează. Fișierele -wal/-shm se strâng odată.
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except sqlite3.Error:
        pass
    for suffix in ("", "-wal", "-shm"):
        try:
            os.chmod(DB_PATH + suffix, 0o600)
        except OSError:
            pass
    conn.execute(
        "CREATE TABLE IF NOT EXISTS cache ("
        " key TEXT PRIMARY KEY, fetched_at REAL, ttl REAL, payload TEXT)"
    )
    return conn


def cache_get(key, max_age=None):
    with _db_lock, _db() as conn:
        row = conn.execute(
            "SELECT fetched_at, ttl, payload FROM cache WHERE key=?", (key,)
        ).fetchone()
    if not row:
        return None
    fetched_at, ttl, payload = row
    age = time.time() - fetched_at
    if age > (max_age if max_age is not None else ttl):
        return None
    return {"age": age, "data": json.loads(payload)}


def cache_put(key, data, ttl):
    with _db_lock, _db() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO cache VALUES (?,?,?,?)",
            (key, time.time(), ttl, json.dumps(data)),
        )


def _sanitize_hydroweb_cache_value(value):
    """Migrare defensivă pentru snapshoturi create înainte de parser v3."""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if (key == "source_url" and isinstance(item, str)
                    and urllib.parse.urlparse(item).hostname ==
                    "hydroweb.next.theia-land.fr"):
                out[key] = "https://hydroweb.next.theia-land.fr/"
            else:
                out[key] = _sanitize_hydroweb_cache_value(item)
        return out
    if isinstance(value, list):
        return [_sanitize_hydroweb_cache_value(item) for item in value]
    return value


def scrub_sensitive_cache():
    """Curăță URL-urile HydroWeb semnate din cache-urile existente.

    Snapshoturile istorice sunt păstrate, dar numai cu proveniența canonică;
    cheia de cache v3, devenită inutilă, este eliminată.
    """
    changed = 0
    with _db_lock, _db() as conn:
        rows = conn.execute(
            "SELECT key, payload FROM cache "
            "WHERE key LIKE 'hist:hydroweb:%' OR key='hydroweb:v4'"
        ).fetchall()
        for key, payload in rows:
            clean = _sanitize_hydroweb_cache_value(json.loads(payload))
            encoded = json.dumps(clean)
            if encoded != payload:
                conn.execute("UPDATE cache SET payload=? WHERE key=?", (encoded, key))
                changed += 1
        changed += conn.execute("DELETE FROM cache WHERE key='hydroweb:v3'").rowcount
    return changed


# chei păstrate permanent (arhiva locală care crește zi de zi)
PERMANENT_PREFIXES = ("hist:", "inhga_day:", "grav2:", "glofas_cell:", "analiza_ai")


def cache_gc(max_age_expirat=30 * 86400):
    """Curăță rândurile expirate de mult și cheile orfane rămase după
    redenumiri de prefix — altfel cache.db crește la nesfârșit."""
    acum = time.time()
    with _db_lock, _db() as conn:
        rows = conn.execute("SELECT key, fetched_at, ttl FROM cache").fetchall()
        sterse = 0
        for key, fetched_at, ttl in rows:
            if key.startswith(PERMANENT_PREFIXES):
                continue
            if acum - fetched_at > max(ttl, 0) + max_age_expirat:
                conn.execute("DELETE FROM cache WHERE key=?", (key,))
                sterse += 1
        # prefixe abandonate de versiuni vechi ale codului; versiunile ERA5
        # de mai jos păstrau la capăt zile cerute, dar încă nepublicate (null).
        for mort in ("grav:%", "era5:%", "era5v2:%", "era5v3:%",
                     "era5pt:v3:%", "era5batch:v1:%",
                     "edo:status:v1", "hidmet:v2"):
            sterse += conn.execute("DELETE FROM cache WHERE key LIKE ?",
                                   (mort,)).rowcount
    return sterse


def daily_snapshot(source, payload):
    """Arhiva locală: o fotografie pe zi pentru fiecare sursă zilnică —
    aplicația își construiește singură istoricul măsurat."""
    try:
        cache_put(f"hist:{source}:{date.today().isoformat()}", payload, 10 ** 9)
    except Exception:
        pass


def history_status():
    with _db_lock, _db() as conn:
        rows = conn.execute(
            "SELECT key FROM cache WHERE key LIKE 'hist:%' OR key LIKE 'inhga_day:%'"
        ).fetchall()
    out = {}
    for (k,) in rows:
        if k.startswith("inhga_day:"):
            src, d = "inhga", k.split(":")[1]
        else:
            _, src, d = k.split(":", 2)
        e = out.setdefault(src, {"zile": 0, "din": d})
        e["zile"] += 1
        if d < e["din"]:
            e["din"] = d
    return out


def history_snapshots(source):
    """Returnează fotografiile zilnice locale, ordonate și fără a le
    confunda cu o arhivă oficială completă."""
    prefix = f"hist:{source}:"
    with _db_lock, _db() as conn:
        rows = conn.execute(
            "SELECT key, payload FROM cache WHERE key LIKE ? ORDER BY key",
            (prefix + "%",),
        ).fetchall()
    out = []
    for key, payload in rows:
        stamp = key[len(prefix):]
        try:
            date.fromisoformat(stamp)
            data = json.loads(payload)
        except (TypeError, ValueError, json.JSONDecodeError):
            continue
        # Arhiva locală s-a acumulat în timp și unele surse și-au schimbat forma
        # (RHMZ: listă la început, dict acum). Consumatorii primesc forma
        # declarată, nu una ghicită — restul rămâne accesibil ca payload brut.
        if isinstance(data, dict):
            data.setdefault("_forma", "dict")
        elif isinstance(data, list):
            data = {"_forma": "lista", "elemente": data}
        out.append({"date": stamp, "data": data})
    return out


# Plafon global de reîmprospătări simultane. `cached()` are single-flight per
# CHEIE, dar o rafală pe chei diferite putea porni zeci de fetch-uri paralele,
# fiecare cu firul lui de cerere și cu memoria payloadului în el.
_FILL_LIMIT = max(1, int(os.environ.get("MONITOR_MAX_FILLS", "6")))
_fill_slots = threading.BoundedSemaphore(_FILL_LIMIT)
_fill_local = threading.local()


class _FillSlot:
    """Ocupă un loc de reîmprospătare — REINTRANT pe același fir.

    Reintranța nu e un rafinament, e obligatorie: `glofas_archive` și
    `glofas_recent` cheamă `glofas_snap`, iar `edo_map` cheamă `edo_status`,
    toate prin `cached()`. Cu un semafor simplu, N fire care își așteaptă
    propria sub-reîmprospătare s-ar bloca definitiv unul pe altul.
    """

    def __enter__(self):
        self.taken = not getattr(_fill_local, "held", False)
        if self.taken:
            _fill_slots.acquire()
            _fill_local.held = True
        return self

    def __exit__(self, *exc):
        if self.taken:
            _fill_local.held = False
            _fill_slots.release()
        return False


def cached(key, ttl, fetch_fn, stale_ok=True):
    """Returnează din cache dacă e proaspăt; altfel refetch. La eroare de
    rețea servește versiunea veche (stale) dacă există, cu marcaj.

    Cereri simultane pe aceeași cheie NU declanșează fetch-uri paralele:
    prima ia lacătul cheii, restul așteaptă și consumă rezultatul ei."""
    hit = cache_get(key)
    if hit:
        return {"data": hit["data"], "cache_age_s": int(hit["age"]), "stale": False}

    with _inflight_lock:
        entry = _inflight.get(key)
        if entry is None:
            entry = _inflight[key] = [threading.Lock(), 0]
        entry[1] += 1
    try:
        with entry[0]:
            hit = cache_get(key)   # altcineva a adus datele cât am așteptat
            if hit:
                return {"data": hit["data"], "cache_age_s": int(hit["age"]),
                        "stale": False}
            # dacă tocmai a eșuat, nu punem toți așteptătorii să reîncerce
            with _inflight_lock:
                failed_at = _last_fail.get(key)
            if failed_at and time.time() - failed_at < FAIL_BACKOFF_S:
                old = cache_get(key, max_age=10 ** 9) if stale_ok else None
                if old:
                    return {"data": old["data"], "cache_age_s": int(old["age"]),
                            "stale": True, "error": "sursa nu a răspuns recent"}
                raise RuntimeError("sursa nu a răspuns recent (backoff)")
            try:
                with _FillSlot():
                    res = _fetch_and_store(key, ttl, fetch_fn, stale_ok)
                # _fetch_and_store poate întoarce copia veche în loc să
                # arunce excepția. Și acesta este un eșec al sursei: păstrăm
                # backoff-ul, altfel fiecare cerere publică ar reîncerca
                # imediat aceeași sursă căzută.
                with _inflight_lock:
                    if res.get("stale"):
                        _last_fail[key] = time.time()
                    else:
                        _last_fail.pop(key, None)
                return res
            except Exception:
                with _inflight_lock:
                    _last_fail[key] = time.time()
                raise
    finally:
        with _inflight_lock:
            entry[1] -= 1
            if entry[1] <= 0:
                _inflight.pop(key, None)
            # marcajele de eșec expiră singure — nu lăsăm dicționarul să crească
            if len(_last_fail) > 256:
                prag = time.time() - FAIL_BACKOFF_S
                for k in [k for k, t in _last_fail.items() if t < prag]:
                    _last_fail.pop(k, None)


def _ensure_background_refresh(key, ttl, fetch_fn):
    """Pornește cel mult un refresh daemon pentru o cheie.

    `cached()` păstrează single-flight-ul real și backoff-ul; registrul separat
    de aici evită să creăm câte un fir care doar așteaptă același lacăt pentru
    fiecare client al unui snapshot expirat.
    """
    with _background_refresh_lock:
        if key in _background_refreshing:
            return True
        _background_refreshing.add(key)

    def refresh():
        try:
            cached(key, ttl, fetch_fn)
        except Exception:
            # Consumatorul a primit deja copia veche sau un răspuns de
            # pregătire. Eșecul rămâne în backoff-ul `cached()` și nu trebuie
            # transformat într-o excepție necapturată a firului daemon.
            pass
        finally:
            with _background_refresh_lock:
                _background_refreshing.discard(key)

    thread = threading.Thread(
        target=refresh,
        name="danube-cache-refresh",
        daemon=True,
    )
    try:
        thread.start()
    except Exception:
        with _background_refresh_lock:
            _background_refreshing.discard(key)
        return False
    return True


def cached_stale_while_revalidate(key, ttl, fetch_fn, *, max_stale):
    """Servește imediat ultimul snapshot complet și îl reîmprospătează în fundal.

    Spre deosebire de `cached()`, o intrare expirată nu ține cererea publică
    deschisă cât timp sunt interogate sursele externe. Dacă nu există încă
    niciun snapshot în limita `max_stale`, `data` este `None`; ruta poate
    răspunde rapid și explicit cu 503/Retry-After.
    """
    hit = cache_get(key)
    if hit:
        return {
            "data": hit["data"],
            "cache_age_s": int(hit["age"]),
            "stale": False,
            "refreshing": False,
        }

    old = cache_get(key, max_age=max_stale)
    refreshing = _ensure_background_refresh(key, ttl, fetch_fn)
    if old:
        return {
            "data": old["data"],
            "cache_age_s": int(old["age"]),
            "stale": True,
            "refreshing": refreshing,
        }
    return {
        "data": None,
        "cache_age_s": None,
        "stale": True,
        "refreshing": refreshing,
    }


def _fetch_and_store(key, ttl, fetch_fn, stale_ok):
    try:
        data = fetch_fn()
        cache_put(key, data, ttl)
        return {"data": data, "cache_age_s": 0, "stale": False}
    except Exception as exc:
        if stale_ok:
            old = cache_get(key, max_age=10 ** 9)
            if old:
                return {
                    "data": old["data"],
                    "cache_age_s": int(old["age"]),
                    "stale": True,
                    "error": public_error(exc),
                }
        raise


# ----------------------------------------------------------------- http ----

# Un upstream ostil sau stricat poate răspunde cu gigaocteți; fără plafon,
# firul care servește cererea îi ține pe toți în memorie și unii ajung base64
# în cache.db. Limitele sunt generoase față de ce trimit sursele reale.
MAX_TEXT_BYTES = 8 * 1024 * 1024
MAX_BINARY_BYTES = 32 * 1024 * 1024
MAX_DATASET_BYTES = 96 * 1024 * 1024   # netCDF/HDF5 (GRACE)
PNG_MAX_PIXELS = 4_000_000             # ~2000×2000; hărțile reale sunt mult sub

def public_error(exc):
    """Cod public stabil pentru o excepție; detaliile rămân numai în log.

    Mesajele bibliotecilor pot conține URL-uri semnate, căi locale, fragmente
    din răspunsul upstream sau adrese interne. API-ul are nevoie de o categorie
    utilă operațional, nu de `str(exc)`.
    """
    if isinstance(exc, urllib.error.HTTPError):
        code = getattr(exc, "code", None)
        return f"upstream_http_{code}" if isinstance(code, int) else "upstream_http_error"
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "upstream_timeout"
    if isinstance(exc, ssl.SSLError):
        return "upstream_tls_error"
    if isinstance(exc, (json.JSONDecodeError, UnicodeError, ValueError,
                        KeyError, IndexError, TypeError, ET.ParseError)):
        return "invalid_upstream_response"
    if isinstance(exc, RuntimeError):
        return "upstream_response_rejected"
    return "upstream_unavailable"


# Limitare de rată pe IEȘIRE, per host. Aceasta NU e o protecție a aplicației
# — de asta se ocupă nginx și Cloudflare, care pot arunca traficul înainte să
# ne coste ceva. E o obligație față de sursele oficiale, pe care le folosim ca
# oaspeți: single-flight din `cached()` apără per CHEIE, dar o rafală pe chei
# diferite (warmup-ul poate declanșa ~700 de cereri către flood-api la cache
# rece) trecea complet nemărginită. Găleată cu jetoane: rafala scurtă e
# permisă, ritmul susținut e plafonat.
_HOST_RATE = {                       # host -> (rafală, jetoane pe secundă)
    "flood-api.open-meteo.com": (20, 8),
    "archive-api.open-meteo.com": (20, 8),
    "www.pegelonline.wsv.de": (10, 4),
}
_DEFAULT_HOST_RATE = (10, 4)
_buckets = {}
_bucket_lock = threading.Lock()


def _throttle(url, timeout=45):
    """Așteaptă până când hostul are un jeton liber. Ridică excepție dacă
    așteptarea ar depăși `timeout` — mai bine o eroare clară decât un fir
    de cerere blocat la nesfârșit."""
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    if not host:
        return
    burst, rate = _HOST_RATE.get(host, _DEFAULT_HOST_RATE)
    with _bucket_lock:
        bucket = _buckets.setdefault(host, [float(burst), time.monotonic()])
    deadline = time.monotonic() + timeout
    while True:
        with _bucket_lock:
            now = time.monotonic()
            bucket[0] = min(float(burst), bucket[0] + (now - bucket[1]) * rate)
            bucket[1] = now
            if bucket[0] >= 1.0:
                bucket[0] -= 1.0
                return
            wait = (1.0 - bucket[0]) / rate
        if time.monotonic() + wait > deadline:
            raise RuntimeError(f"limitare locală de rată către {host}")
        time.sleep(min(wait, 0.25))


def _read_bounded(resp, max_bytes):
    """Citește cel mult max_bytes; depășirea e eroare, nu trunchiere tăcută."""
    raw = resp.read(max_bytes + 1)
    if len(raw) > max_bytes:
        raise RuntimeError(
            f"răspuns upstream peste limita admisă de {max_bytes} octeți")
    return raw


class _SameHostRedirect(urllib.request.HTTPRedirectHandler):
    """Păstrează un request autentificat pe același host HTTPS și port 443.

    Catalogul și toate activele HydroWeb verificate la implementare rămân pe
    hostul oficial. Dacă furnizorul introduce un storage host, conectorul
    eșuează închis până când destinația nouă este revizuită explicit.
    """

    def __init__(self, host):
        self.host = (host or "").lower().rstrip(".")

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        parsed = urllib.parse.urlparse(newurl)
        host = (parsed.hostname or "").lower().rstrip(".")
        try:
            port = parsed.port
        except ValueError:
            port = -1
        if (parsed.scheme != "https" or host != self.host or parsed.username
                or parsed.password or port not in (None, 443)):
            raise urllib.error.HTTPError(
                newurl, code, "redirect respins: destinație HTTPS neașteptată",
                headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


# ------------------------------------------------ ancore TLS per host -------
# www.hydroinfo.hu (OVF) a reînnoit certificatul pe 25.08.2026, dar serverul
# trimite alt intermediar („e-Szigno OV TLS CA 2026”) decât emitentul real al
# certificatului frunză („e-Szigno RSA OV TLS CA 2026”). Browserele repară
# lanțul descărcând emitentul din AIA; urllib nu face asta, așa că fetch-ul
# eșua cu „unable to get local issuer certificate”, iar tabelul Dunării
# rămânea blocat pe snapshotul din 25.08. Mai jos sunt cele două certificate
# CA PUBLICE care închid lanțul: intermediarul corect (AIA:
# http://ovtlsca2026-ca.e-szigno.hu/ovtlsca2026.crt) și rădăcina
# „e-Szigno RSA TLS Root CA 2025” în varianta cross-semnată de
# „Microsec e-Szigno Root CA 2009”, care există în depozitul de sistem.
# Ancorele se ADAUGĂ la depozitul implicit — verificarea TLS rămâne completă;
# nu este verify=off, iar dacă OVF își repară lanțul nimic nu se schimbă.

_HYDROINFO_EXTRA_CA = """\
-----BEGIN CERTIFICATE-----
MIIGPTCCBCWgAwIBAgINAUD2P2jVGzuXbGcgCjANBgkqhkiG9w0BAQ0FADBgMQsw
CQYDVQQGEwJIVTERMA8GA1UEBwwIQnVkYXBlc3QxFjAUBgNVBAoMDU1pY3Jvc2Vj
IEx0ZC4xJjAkBgNVBAMMHWUtU3ppZ25vIFJTQSBUTFMgUm9vdCBDQSAyMDI1MB4X
DTI2MDMxODE0MDAwMFoXDTI5MDMxNzEzNTk1OVowdzELMAkGA1UEBhMCSFUxETAP
BgNVBAcMCEJ1ZGFwZXN0MRYwFAYDVQQKDA1NaWNyb3NlYyBMdGQuMRcwFQYDVQRh
DA5WQVRIVS0yMzU4NDQ5NzEkMCIGA1UEAwwbZS1Temlnbm8gUlNBIE9WIFRMUyBD
QSAyMDI2MIIBojANBgkqhkiG9w0BAQEFAAOCAY8AMIIBigKCAYEAtZhDf+jYTCk5
bbEzOC5au8bIi5U0ZloioOy0DtQcEV6w902/Ag5ohz6MVu6HqulwDbYmd9v0anI9
J5XvC+JYHvxyfWxXTJ00ZFW/wo4lSrH2FmkRx/Tggmvw4NsgBkq2cH+nEQsu79dA
u3jBvARqnaDyd5DjOLMNX2FHNZNUiGSU0yp089A1DAiT1CMt/fgnEdtrLMDeNCG9
GwYlS00s5ShJhpdAE2LbuoJLG0Aq13eRN6sHu18JJS4X8MCQ1xkoDK/BCozRBqxO
3+lZ+Qm1A5EMDoTEcm3vYDYzeJ/ScY3T+h7yemjmIcdTgpgHDbYh/n3B16tO330u
H46KBTkycchoRYCcGrp/r1UqHNvHO67UXwYUIc/y9ir4pDeDwfL6CosikvgMucCK
C+V10BStk3+a/RkZQGx5M3sKyJosSf2eq9ILyrCFa1oCQM82CF0zD39OiH7fd3db
zbDSmYd2Eg4E3XH1VZyBOeVmAL/Ae88myg+9/q9pyBQQFHyJABFRAgMBAAGjggFd
MIIBWTAPBgNVHRMBAf8EBTADAQH/MA4GA1UdDwEB/wQEAwIBBjATBgNVHSUEDDAK
BggrBgEFBQcDATARBgNVHSAECjAIMAYGBFUdIAAwHQYDVR0OBBYEFGJVSSlLTSkA
wv7doULMImWrrMd5MB8GA1UdIwQYMBaAFHzx4i7GSbEDeMkgreAcnMRLyX/sMEcG
A1UdHwRAMD4wPKA6oDiGNmh0dHA6Ly90bHNyb290Y2EyMDI1LWNybC5lLXN6aWdu
by5odS90bHNyb290Y2EyMDI1LmNybDCBhAYIKwYBBQUHAQEEeDB2MDEGCCsGAQUF
BzABhiVodHRwOi8vdGxzcm9vdGNhMjAyNS1vY3NwLmUtc3ppZ25vLmh1MEEGCCsG
AQUFBzAChjVodHRwOi8vdGxzcm9vdGNhMjAyNS1jYS5lLXN6aWduby5odS90bHNy
b290Y2EyMDI1LmNydDANBgkqhkiG9w0BAQ0FAAOCAgEAO9kV7eUFUdotj01+trNb
4dwMDtPvUPQ9DiDfgTf02CUewAM94iaujidnyOkH4JXla5A6Yn1f0smghGxmRIsa
aADNpGNnCirpCw0aanWA9AEyo8vfwKYSImdOLCJFC3pNmK4CCUqsoNhI60lfjVT3
fiIsetORO9n0L7E7qWT35QiS7wvKu6aowgS0j2kJWyfogQuLuw/ciMqfg6nCE+Tp
i1gHkVuTHuxDxFzFEIn0ZjFSt0WkAMnv1Cs5k6QJVZ0WGhAAkpexZlXsOChMVUrm
71MRIOwDV6tau16NzIbAWXQKUojsE1ZJZaZHOWDlOvFUl/vstL00RsomxNxVlgtA
Ava+HdA8lrFvL/DSRDB1N35Yn/RB2hfjPeXybJVbgS9YmuZW9k2pYvuDlQmFkVO1
+b+DNzRLvAdnmB7+hViwf7Z1aFmvbemQGtYi+L62mt+Le0MLtZyBXkxQ4opwZlA/
BM87uDoExTr4DXx/lYd8edPF3Is2CYwrs/o2ND3Hh6v1WMduMbsRXHh1gwzetgfD
X30ACMg8ZqphpzmfRWD9IW40QBY7LRX6oN9Y9cPDclGCefS3v+g9boKStz7/Yhrm
knkZWb2Ny0q/uRz0GfRB8AVYIO2sPcVT8+ElBXEueUXKZjnKiRSPTk0JD5FMLLSk
9XMg3jcrY4ps+i7nizoNe0A=
-----END CERTIFICATE-----
-----BEGIN CERTIFICATE-----
MIIFoTCCBImgAwIBAgINATEa+5J6hX9i0JWCCjANBgkqhkiG9w0BAQsFADCBgjEL
MAkGA1UEBhMCSFUxETAPBgNVBAcMCEJ1ZGFwZXN0MRYwFAYDVQQKDA1NaWNyb3Nl
YyBMdGQuMScwJQYDVQQDDB5NaWNyb3NlYyBlLVN6aWdubyBSb290IENBIDIwMDkx
HzAdBgkqhkiG9w0BCQEWEGluZm9AZS1zemlnbm8uaHUwHhcNMjUwNzMwMTUxNTAw
WhcNMjkxMjMwMDkxNDU5WjBgMQswCQYDVQQGEwJIVTERMA8GA1UEBwwIQnVkYXBl
c3QxFjAUBgNVBAoMDU1pY3Jvc2VjIEx0ZC4xJjAkBgNVBAMMHWUtU3ppZ25vIFJT
QSBUTFMgUm9vdCBDQSAyMDI1MIICIjANBgkqhkiG9w0BAQEFAAOCAg8AMIICCgKC
AgEAoc3tWRO/7f76XCROhCTaYB8lXjXjdoqzDdoociAA5Rs1BvK3Zj7nFHX8v4SU
JB8RFlIEHt3f9pV5ntLXLYdupK2Rg3c2MyYN53FkIPVjSwWfYLKEee0z7BJMsxsq
n+udsO6Ve9nJsCijbvc3fIXjXiAKHB1cjVJNozDGcriWmmMZWu8nT9PQ0QbQV3xQ
1F+P0Vo2gIgwgWFHFCznOVsnSLvn5/z5dfOd1SEF/tq5iy/7s33jZgMwMscxxKSm
+qxIdqlJjO3Cq7J3x+kuFdccGQxkRjzqBa0vYCLcqJDy1GGZWpDr9jEYaw2s1w8T
ZG0QzLNzhP1AnspAkvsXnQgZC6AXFjR2zXxeDL4tRISuB8UsW54Bi6bVZsB48Fsb
eMJat++PMP7Wikkvm1XzB2OEMhWTmgfpJLZCf5HVtkxmwExqukEsw93yNjX9PgGL
ByFZPSO3UJhZ+ip553skB3HIG/LDPchrPVeUdkC+E4ere9EPFnptFJ6d9YlYOeGk
CaH8XvImyX7lSXaOBo/c61X6L3hICkYUDYYjtGPs8Aj43AJ8zFrtAVGd4oKVcfiv
k03aYEaelHRV18zPMSVSO27Qokk5La35cj9v15pI3mK7KieUge7+WGF0vXYzg1Ff
yXqp3n5mOebXrhv7soBYpcFg8QyVakrf/iDtfmsCIcWWn/UCAwEAAaOCATUwggEx
MA8GA1UdEwEB/wQFMAMBAf8wDgYDVR0PAQH/BAQDAgEGMBMGA1UdJQQMMAoGCCsG
AQUFBwMBMBEGA1UdIAQKMAgwBgYEVR0gADAdBgNVHQ4EFgQUfPHiLsZJsQN4ySCt
4BycxEvJf+wwHwYDVR0jBBgwFoAUyw/G30JDzD3LtUgjoRp6piq7NGgwNgYDVR0f
BC8wLTAroCmgJ4YlaHR0cDovL2NybC5lLXN6aWduby5odS9yb290Y2EyMDA5LmNy
bDBuBggrBgEFBQcBAQRiMGAwKwYIKwYBBQUHMAGGH2h0dHA6Ly9yb290b2NzcDIw
MDkuZS1zemlnbm8uaHUwMQYIKwYBBQUHMAKGJWh0dHA6Ly93d3cuZS1zemlnbm8u
aHUvcm9vdGNhMjAwOS5jcnQwDQYJKoZIhvcNAQELBQADggEBADpWte8hztVBdyhx
5TDMHOSWv9xj9Wv1xUEkdqXkqh6ic3GHMZUBp0U3pOZ0K+ejXYIQCU1rr6JUzuNR
cGNfTy9tIP/A1zN1g7ivsRA3xtmgkdpiZ0ZLcyXIcmzH6cfcXU7SYUmvK5NemB52
8QvR25eQzAuNqkkeZqDqtU8XZftkRQFRVpLCsUnX2BX6IuKzR/u83r3WwR7fOy8e
hrQ9rkJgcB3J1tnACofpwnRttl1KbWAH0OkAclYxmcjIvK6y5FnNbjrgLs8gc725
M4FfPfLjiEsLB+Qf9VlmqXQRg0jcjJPl06AWGboslv7KYB5T6O+z9b/y5vZ6iJwA
Hs9XKuQ=
-----END CERTIFICATE-----
"""

_EXTRA_CA_PEM = {"www.hydroinfo.hu": _HYDROINFO_EXTRA_CA}
_extra_ca_contexts = {}


def _ssl_context_for(url):
    host = (urllib.parse.urlparse(url).hostname or "").lower().rstrip(".")
    pem = _EXTRA_CA_PEM.get(host)
    if pem is None:
        return None
    ctx = _extra_ca_contexts.get(host)
    if ctx is None:
        ctx = ssl.create_default_context()
        ctx.load_verify_locations(cadata=pem)
        _extra_ca_contexts[host] = ctx
    return ctx


def http_get(url, timeout=25, binary=False, max_bytes=None, *, same_host=False):
    _throttle(url)
    limit = max_bytes if max_bytes is not None else (
        MAX_BINARY_BYTES if binary else MAX_TEXT_BYTES)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    if same_host:
        opener = urllib.request.build_opener(
            _SameHostRedirect(urllib.parse.urlparse(url).hostname))
        response = opener.open(req, timeout=timeout)
    else:
        response = urllib.request.urlopen(req, timeout=timeout, context=_ssl_context_for(url))
    with response as resp:
        raw = _read_bounded(resp, limit)
    return raw if binary else raw.decode("utf-8", errors="replace")


def http_json(url, timeout=25, max_bytes=None, *, same_host=False):
    return json.loads(http_get(url, timeout=timeout, max_bytes=max_bytes, same_host=same_host))


def _validated_https_url(url, allowed_hosts):
    """Respinge URL-uri dinamice în afara hosturilor publice așteptate.

    Unele cataloage oficiale întorc chiar ele URL-ul activului. Fără această
    barieră, o modificare rău-intenționată a catalogului ar transforma serverul
    într-un proxy către o adresă internă sau către un host terț.
    """
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    if parsed.scheme != "https" or not host or parsed.username or parsed.password:
        raise RuntimeError("URL extern respins: este necesar HTTPS fără credențiale în URL")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address and not address.is_global:
        raise RuntimeError("URL extern respins: adresă IP nepublică")
    allowed = {item.lower().rstrip(".") for item in allowed_hosts}
    if host not in allowed:
        raise RuntimeError("URL extern respins: host neașteptat")
    return url


# ------------------------------------------------------ registru puncte ----
# Puncte GloFAS (Copernicus) pe Dunăre. Coordonatele sunt candidate; celula
# de grilă exactă a râului se determină automat (snap) și se ține în cache.
# km = kilometrul fluvial navigabil (de la Sulina spre amonte), aproximativ.

GLOFAS_POINTS = {
    "regensburg":    {"name": "Regensburg (DE)",            "lat": 49.020, "lon": 12.100, "km": 2379, "country": "DE"},
    "passau":        {"name": "Passau–Achleiten (DE/AT)",   "lat": 48.580, "lon": 13.505, "km": 2223, "country": "DE/AT", "tight": True},
    "linz":          {"name": "Linz (AT)",                  "lat": 48.310, "lon": 14.290, "km": 2135, "country": "AT"},
    "viena":         {"name": "Viena (AT)",                 "lat": 48.190, "lon": 16.420, "km": 1929, "country": "AT"},
    "hofkirchen":    {"name": "Hofkirchen (DE)",            "lat": 48.676, "lon": 13.115, "km": 2257, "country": "DE", "tight": True},
    "bratislava":    {"name": "Bratislava (SK)",            "lat": 48.135, "lon": 17.115, "km": 1869, "country": "SK"},
    "budapesta":     {"name": "Budapesta (HU)",             "lat": 47.480, "lon": 19.055, "km": 1647, "country": "HU"},
    "mohacs":        {"name": "Mohács (HU)",                "lat": 45.995, "lon": 18.685, "km": 1447, "country": "HU"},
    "novi_sad":      {"name": "Novi Sad (RS)",              "lat": 45.255, "lon": 19.860, "km": 1255, "country": "RS"},
    "bazias":        {"name": "Baziaș (intrarea în RO)",    "lat": 44.775, "lon": 21.325, "km": 1071, "country": "RO"},
    "pf1_amonte":    {"name": "Porțile de Fier I – amonte", "lat": 44.665, "lon": 22.520, "km": 943,  "country": "RO"},
    "gruia":         {"name": "Gruia (aval PF II)",         "lat": 44.270, "lon": 22.700, "km": 851,  "country": "RO"},
    "calafat":       {"name": "Calafat",                    "lat": 43.980, "lon": 22.930, "km": 795,  "country": "RO"},
    "corabia":       {"name": "Corabia",                    "lat": 43.755, "lon": 24.500, "km": 630,  "country": "RO"},
    "zimnicea":      {"name": "Zimnicea",                   "lat": 43.615, "lon": 25.365, "km": 554,  "country": "RO"},
    "giurgiu":       {"name": "Giurgiu",                    "lat": 43.870, "lon": 25.955, "km": 493,  "country": "RO"},
    "oltenita":      {"name": "Oltenița",                   "lat": 44.060, "lon": 26.635, "km": 430,  "country": "RO"},
    "calarasi":      {"name": "Călărași (Chiciu)",          "lat": 44.125, "lon": 27.270, "km": 375,  "country": "RO"},
    # zona Cernavodă e despletită (Borcea/Dunărea Veche/Bala); modelul duce
    # brațul principal pe Borcea — celula de mai jos e acel braț, nu canalul
    "cernavoda":     {"name": "Cernavodă (braț principal)", "lat": 44.375, "lon": 27.800, "km": 300,  "country": "RO", "tight": True},
    "harsova":       {"name": "Hârșova",                    "lat": 44.680, "lon": 27.940, "km": 253,  "country": "RO"},
    "braila":        {"name": "Brăila",                     "lat": 45.245, "lon": 27.970, "km": 170,  "country": "RO"},
    "galati":        {"name": "Galați",                     "lat": 45.420, "lon": 28.075, "km": 150,  "country": "RO"},
    "isaccea":       {"name": "Isaccea",                    "lat": 45.265, "lon": 28.465, "km": 100,  "country": "RO"},
    "ceatal_izmail": {"name": "Ceatal Izmail (intrare deltă)", "lat": 45.215, "lon": 28.720, "km": 80, "country": "RO/UA", "tight": True},
    "brat_chilia":   {"name": "Brațul Chilia",              "lat": 45.320, "lon": 28.860, "km": 60,  "country": "RO/UA", "tight": True},
    "brat_tulcea":   {"name": "Brațul Tulcea",              "lat": 45.180, "lon": 28.800, "km": 65,  "country": "RO", "tight": True},
    "brat_sulina":   {"name": "Brațul Sulina",              "lat": 45.155, "lon": 29.100, "km": 40,  "country": "RO", "tight": True},
    "brat_sf_gheorghe": {"name": "Brațul Sf. Gheorghe",     "lat": 45.050, "lon": 29.080, "km": 55,  "country": "RO", "tight": True},
}

# Puncte pentru precipitații (ERA5) — sub-bazine relevante pentru Dunăre.
PRECIP_POINTS = {
    "bazin_superior": {"name": "Bazin superior (Passau, DE/AT)", "lat": 48.57, "lon": 13.45},
    "bazin_mijlociu": {"name": "Bazin mijlociu (Budapesta, HU)", "lat": 47.50, "lon": 19.05},
    "oltenia":        {"name": "Oltenia (Craiova)",              "lat": 44.32, "lon": 23.80},
    "muntenia":       {"name": "Muntenia (București)",           "lat": 44.43, "lon": 26.10},
    "moldova_sud":    {"name": "Sud-estul României (Galați)",    "lat": 45.45, "lon": 28.05},
    "delta":          {"name": "Delta Dunării (Tulcea)",         "lat": 45.17, "lon": 28.80},
}

ERA5_EXPECTED_DELAY_DAYS = 5
ERA5_MAX_AGE_DAYS = ERA5_EXPECTED_DELAY_DAYS + 2


def _era5_daily_payload(daily, include_snow=False, today=None):
    """Normalize an ERA5 daily block to the last usable precipitation day.

    Open-Meteo accepts an end date newer than the ERA5 publication horizon and
    returns those requested days with null values.  Keeping those dates in the
    public series makes ``time[-1]`` look newer than the evidence.  Preserve
    any internal gaps, but remove only the pending null-only tail and expose
    both dates explicitly.
    """
    times = list(daily.get("time") or [])
    precip = list(daily.get("precipitation_sum") or [])
    if not times or len(times) != len(precip):
        raise RuntimeError("răspuns ERA5 fără serie zilnică aliniată")
    available = [i for i, value in enumerate(precip) if value is not None]
    if not available:
        raise RuntimeError("răspuns ERA5 fără precipitații disponibile")
    last = available[-1]
    today = today or date.today()
    age = max(0, (today - date.fromisoformat(times[last])).days)
    out = {
        "time": times[:last + 1],
        "precip": precip[:last + 1],
        "data_through": times[last],
        "requested_through": times[-1],
        "pending_days": len(times) - last - 1,
        "data_age_days": age,
        "expected_delay_days": ERA5_EXPECTED_DELAY_DAYS,
        "source_fresh": age <= ERA5_MAX_AGE_DAYS,
    }
    if include_snow:
        snow = list(daily.get("snowfall_sum") or [])
        if snow and len(snow) != len(times):
            raise RuntimeError("răspuns ERA5 cu seria de ninsoare nealiniată")
        out["snow"] = snow[:last + 1] if snow else []
    return out


# puncte-proxy distribuite pe bazinul superior (la Achleiten): câmpie + alpin,
# pentru media de precipitații folosită în bilanțul „unde e apa"
UPPER_BASIN_POINTS = [
    ("passau",    48.57, 13.45),   # valea Dunării, câmpie
    ("regensburg", 49.02, 12.10),  # Bavaria de nord
    ("ulm",       48.40, 10.00),   # Dunărea șvabă
    ("salzburg",  47.80, 13.04),   # prealpin
    ("inn_tirol", 47.27, 11.40),   # valea Innului, alpin
    ("inn_sud",   46.95, 10.50),   # Alpii înalți (Engadin/Tirolul de sus)
]


def era5_point(tag, lat, lon, start_year):
    """Serie zilnică de precipitații pentru un punct arbitrar (cache separat)."""
    start = f"{start_year}-01-01"
    end = (date.today() - timedelta(days=3)).isoformat()

    def fetch():
        qs = urllib.parse.urlencode(
            {"latitude": lat, "longitude": lon, "start_date": start,
             "end_date": end, "daily": "precipitation_sum", "timezone": "UTC",
             # Pentru comparații multidecenale avem nevoie de aceeași
             # reanaliză în toată seria. Implicitul Open-Meteo „Best Match”
             # combină IFS, ERA5 și ERA5-Land și se poate schimba în timp.
             "models": "era5"})
        d = http_json(f"{ARCHIVE_API}?{qs}")
        return _era5_daily_payload(d["daily"])

    return cached(f"era5pt:v4:{tag}:{start_year}", 24 * 3600, fetch)


def _era5_batch(cache_group, points, start_year, include_snow=False):
    """Fetch fixed monitor points in one documented multi-coordinate request.

    Besides being faster, this keeps a cold cache from issuing a burst of
    long-history calls and tripping the provider's rate limit.
    """
    start = f"{start_year}-01-01"
    end = (date.today() - timedelta(days=3)).isoformat()
    daily = ("precipitation_sum,snowfall_sum" if include_snow
             else "precipitation_sum")

    def fetch():
        qs = urllib.parse.urlencode({
            "latitude": ",".join(str(lat) for _, lat, _ in points),
            "longitude": ",".join(str(lon) for _, _, lon in points),
            "start_date": start,
            "end_date": end,
            "daily": daily,
            "timezone": "UTC",
            "models": "era5",
        }, safe=",")
        payload = http_json(f"{ARCHIVE_API}?{qs}")
        rows = payload if isinstance(payload, list) else [payload]
        if len(rows) != len(points):
            raise RuntimeError("răspuns ERA5 incomplet pentru punctele grupate")
        out = {}
        for (tag, _, _), row in zip(points, rows):
            values = row["daily"]
            out[tag] = _era5_daily_payload(values, include_snow)
        return out

    key = f"era5batch:v2:{cache_group}:{start_year}"
    return cached(key, 24 * 3600, fetch)


def _era5_monitor_batch(start_year):
    """All monitor coordinates in one request, with coordinate aliases.

    The upper-basin Passau proxy is the same coordinate as the public
    ``bazin_superior`` series, so it is requested only once.
    """
    aliases = {"regional": {}, "upper": {}}
    points = []
    by_coordinate = {}

    def register(group, public_tag, lat, lon):
        coordinate = (lat, lon)
        internal_tag = by_coordinate.get(coordinate)
        if internal_tag is None:
            internal_tag = f"p{len(points)}"
            by_coordinate[coordinate] = internal_tag
            points.append((internal_tag, lat, lon))
        aliases[group][public_tag] = internal_tag

    for pid, p in PRECIP_POINTS.items():
        register("regional", pid, p["lat"], p["lon"])
    for tag, lat, lon in UPPER_BASIN_POINTS:
        register("upper", tag, lat, lon)

    result = _era5_batch("monitor", points, start_year, include_snow=True)
    data = {
        group: {tag: result["data"][internal]
                for tag, internal in mapping.items()}
        for group, mapping in aliases.items()
    }
    return {**result, "data": data}


def era5_precip_all(start_year):
    """All six public precipitation zones from the shared monitor request."""
    result = _era5_monitor_batch(start_year)
    return {**result, "data": result["data"]["regional"]}


def era5_upper_basin(start_year):
    """All six upper-basin proxy points from the shared monitor request."""
    result = _era5_monitor_batch(start_year)
    return {**result, "data": result["data"]["upper"]}


# --------------------------------------------------------------- GloFAS ----

FLOOD_API = "https://flood-api.open-meteo.com/v1/flood"


def _flood_call(lat, lon, extra):
    qs = urllib.parse.urlencode(
        {"latitude": f"{lat:.4f}", "longitude": f"{lon:.4f}",
         "daily": "river_discharge", **extra}
    )
    url = f"{FLOOD_API}?{qs}"
    for attempt in range(4):
        try:
            return http_json(url)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 3:
                raise
            time.sleep(8 * (attempt + 1))  # rate-limit: așteaptă și reia


def _flood_multi_call(points, extra):
    """Un singur apel GloFAS pentru mai multe coordonate fixe."""
    qs = urllib.parse.urlencode({
        "latitude": ",".join(f"{point['lat']:.5f}" for point in points),
        "longitude": ",".join(f"{point['lon']:.5f}" for point in points),
        "daily": "river_discharge",
        **extra,
    }, safe=",")
    url = f"{FLOOD_API}?{qs}"
    for attempt in range(4):
        try:
            payload = http_json(url, timeout=60)
            rows = payload if isinstance(payload, list) else [payload]
            if len(rows) != len(points):
                raise RuntimeError("răspuns GloFAS incomplet pentru secțiunile grupate")
            return rows
        except urllib.error.HTTPError as exc:
            if exc.code != 429 or attempt == 3:
                raise
            time.sleep(8 * (attempt + 1))


def glofas_snap(point_id):
    """Găsește celula de grilă GloFAS care conține efectiv albia fluviului:
    scanează vecinătatea coordonatei candidate și alege celula cu debitul
    maxim. Rezultatul se ține în cache un an."""
    p = GLOFAS_POINTS[point_id]

    # pentru brațele deltei căutăm doar în imediata vecinătate, altfel celula
    # ar putea "sări" pe brațul alăturat, care are debit mai mare
    offsets = (-0.05, 0.0, 0.05) if p.get("tight") else (-0.05, 0.0, 0.05, -0.10, 0.10)

    def find():
        best = (None, None, -1.0)
        for dlat in offsets:
            for dlon in offsets:
                try:
                    d = _flood_call(p["lat"] + dlat, p["lon"] + dlon,
                                    {"past_days": 3, "forecast_days": 1})
                    vals = [v for v in d["daily"]["river_discharge"] if v]
                    peak = max(vals) if vals else 0.0
                    if peak > best[2]:
                        best = (d["latitude"], d["longitude"], peak)
                except Exception:
                    continue
        if best[0] is None:
            raise RuntimeError(f"nicio celulă GloFAS validă pentru {point_id}")
        return {"lat": best[0], "lon": best[1], "peak_seen": best[2]}

    return cached(f"glofas_cell:{point_id}", 365 * 86400, find)["data"]


def glofas_recent(point_id, past_days=30, forecast_days=7):
    cell = glofas_snap(point_id)

    def fetch():
        d = _flood_call(cell["lat"], cell["lon"],
                        {"past_days": past_days, "forecast_days": forecast_days})
        return {"time": d["daily"]["time"],
                "discharge": d["daily"]["river_discharge"],
                "cell": cell}

    return cached(f"glofas_recent:{point_id}:{past_days}:{forecast_days}",
                  3 * 3600, fetch)


def glofas_archive(point_id, start_year):
    """Serie zilnică istorică (GloFAS) de la 1 ianuarie start_year până azi."""
    cell = glofas_snap(point_id)
    start = f"{start_year}-01-01"
    end = date.today().isoformat()

    def fetch():
        d = _flood_call(cell["lat"], cell["lon"],
                        {"start_date": start, "end_date": end})
        return {"time": d["daily"]["time"],
                "discharge": d["daily"]["river_discharge"],
                "cell": cell}

    return cached(f"glofas_arch:{point_id}:{start_year}", 24 * 3600, fetch)


# ----------------------------------------------------- ERA5 precipitații ----

ARCHIVE_API = "https://archive-api.open-meteo.com/v1/archive"


def era5_precip(point_id, start_year):
    p = PRECIP_POINTS[point_id]
    start = f"{start_year}-01-01"
    # ERA5 are întârziere de câteva zile
    end = (date.today() - timedelta(days=3)).isoformat()

    def fetch():
        qs = urllib.parse.urlencode(
            {"latitude": p["lat"], "longitude": p["lon"],
             "start_date": start, "end_date": end,
             "daily": "precipitation_sum,snowfall_sum", "timezone": "UTC",
             "models": "era5"}
        )
        d = http_json(f"{ARCHIVE_API}?{qs}")
        return {**_era5_daily_payload(d["daily"], include_snow=True),
                "point": p}

    return cached(f"era5v4:{point_id}:{start_year}", 24 * 3600, fetch)


# ---------------------------------------------------------- PEGELONLINE ----
# Serviciul federal german al căilor navigabile (WSV) — include și stațiile
# austriece VIA DONAU. Date orare/15-min de nivel (W) și debit (Q).

PEGEL_API = "https://www.pegelonline.wsv.de/webservices/rest-api/v2"


def pegelonline_stations():
    def fetch():
        data = http_json(f"{PEGEL_API}/stations.json?waters=DONAU&includeTimeseries=true"
                         "&includeCurrentMeasurement=true")
        out = []
        for s in data:
            ts = {t["shortname"]: t for t in s.get("timeseries", [])}
            entry = {
                "uuid": s["uuid"], "name": s["longname"].title(),
                "km": s.get("km"), "agency": s.get("agency"),
                "params": sorted(ts.keys()),
            }
            for pname in ("W", "Q"):
                t = ts.get(pname)
                if t and t.get("currentMeasurement"):
                    entry[pname.lower()] = {
                        "value": t["currentMeasurement"].get("value"),
                        "unit": t.get("unit"),
                        "ts": t["currentMeasurement"].get("timestamp"),
                    }
            out.append(entry)
        out.sort(key=lambda x: -(x["km"] or 0))
        return out

    return cached("pegel_stations", 900, fetch)


def pegelonline_series(uuid, param="W", days=10):
    param = "Q" if param.upper() == "Q" else "W"
    days = max(1, min(int(days), 30))

    def fetch():
        d = http_json(f"{PEGEL_API}/stations/{uuid}/{param}/measurements.json?start=P{days}D")
        return {"param": param,
                "time": [m["timestamp"] for m in d],
                "values": [m["value"] for m in d]}

    return cached(f"pegel_series:{uuid}:{param}:{days}", 900, fetch)


# ------------------------------------------------------------- INHGA RO ----
# Buletinul zilnic „Diagnoza și prognoza hidrologică pentru Dunăre" —
# hidro.ro (WordPress). Extragem cifrele-cheie + textul oficial integral.

INHGA_LIST = "https://www.hidro.ro/bulletin_type/diagnoza-si-prognoza-pentru-dunare/"
INHGA_CACHE_KEY = "inhga_bulletin:v3"
INHGA_CACHE_TTL_S = 30 * 60
# hidro.ro strânge mâna TLS în zeci de secunde, nu în zecimi: 9–40 s
# măsurat la incidentul din 13.09.2026, cu TCP-ul conectat instant.
# Bugetul implicit de 25 s cădea peste mijlocul acelui interval, iar
# `cached()` servea corect snapshotul vechi — buletinul publicat apărea
# ca livrare de rezervă. Bugetul e per cerere și acoperă strângerea de mână;
# cele două cereri secvențiale stau sub `proxy_read_timeout 180s` de la
# margine, dar timeoutul rămâne per operație, nu un plafon dur pe apel.
INHGA_HTTP_TIMEOUT_S = 45


def _strip_tags(html):
    text = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html, flags=re.S | re.I)
    text = re.sub(r"<[^>]+>", "\n", text)
    text = html_lib.unescape(text)
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n", text)


def _num(s):
    return float(s.replace(".", "").replace(",", ".")) if s else None


def _inhga_text(html):
    """Textul buletinului cu diacritice normalizate și „m³/s” lipit la loc."""
    # „ȋ” (U+020B) și „ӑ” chirilic (U+04D3) apar în aceleași buletine în locul
    # lui „î” și „ă”.
    t = (_strip_tags(html).replace("ş", "ș").replace("ţ", "ț")
         .replace("Ş", "Ș").replace("Ţ", "Ț").replace("ȋ", "î")
         .replace("ӑ", "ă").replace("Ӑ", "Ă"))
    t = re.sub(r"\bBazias(?=\))", "Baziaș", t, flags=re.I)
    return re.sub(r"m\s*\n\s*3\s*\n\s*/s", " m³/s", t)


def _inhga_bazias_reading(text, verb):
    """Leagă valoarea și tendința de aceeași secțiune și aceeași afirmație."""
    # Verificăm subiectul înainte de numărare. „Debitul prognozat ... a fost”
    # nu este diagnoză și nici nu invalidează o măsurătoare alăturată.
    # Acceptăm și fragmente care încep direct cu numele secțiunii.
    subject = r"Debitul la intrarea [îi]n [țt]ar[ăa] \(sec[țt]iunea "
    anchor = rf"(?:^|(?:^|[.!?]\s+|\n\s*){subject})Baziaș\) *{verb}\b"
    text = re.sub(r"[^\S\n]+", " ", text.strip())
    anchors = list(re.finditer(anchor, text, re.I))
    if len(anchors) != 1:
        return None, None

    # Recunoaștem formula publicată fără a căuta liber „valoarea de” în
    # restul frazei. Aceasta poate aparține altei stații ori prognozei.
    trend = r"(?:relativ )?(?P<trend>staționar|în (?:ușoară )?(?:creștere|scădere)(?: ușoară)?)"
    if verb == "a fost":
        context = r"(?: la ora \d{1,2}[.:]\d{2})?(?:, (?:situându-se )?sub media lunii)?"
        wording = r"(?:,? la valoarea de|, având valoarea de|,? în jurul valorii de)"
    else:
        context = (r"(?: în (?:prima zi|primele (?:două|trei|patru|cinci|șase|\d+) zile)"
                   r"(?: a intervalului| ale intervalului)?)?")
        wording = r"(?: până)? la valoarea de"
    flow = r"(?P<value>(?:[0-9]{1,3}\.[0-9]{3}|[0-9]{1,5})(?:,[0-9]+)?)\s*m\s*[³3]\s*/\s*s\b"
    clause = " ".join(text[anchors[0].end():].split())
    m = re.match(rf"(?:(?:de |la valoarea de *)?|{trend}{context}{wording} *){flow}", clause, re.I)
    if not m:
        return None, None
    return m["value"], re.sub(r"^în ", "", m["trend"], flags=re.I) if m["trend"] else None


def _inhga_issue(title):
    normalized = " ".join(_plain_ro(title).split())
    m = re.fullmatch(
        r"diagnoza si prognoza hidrologica pentru dunare la intrarea in tara "
        r"si pe sectorul romanesc [–—-] (\d{2})\.(\d{2})\.(\d{4})", normalized)
    if not m:
        raise ValueError("titlu zilnic INHGA necunoscut")
    day, month, year = map(int, m.groups())
    issue = date(year, month, day)
    if issue > date.today():
        raise ValueError("buletin INHGA din viitor")
    return issue


def _inhga_daily_index(page):
    """Data este în titlu. Permalinkul poate repeta data de ieri."""
    if page not in range(1, 6):
        raise ValueError("pagină INHGA în afara arhivei recente")
    url = INHGA_LIST if page == 1 else f"{INHGA_LIST}page/{page}/"
    listing = http_get(url, timeout=INHGA_HTTP_TIMEOUT_S, same_host=True)
    links = {}
    for heading in re.findall(r'<h2\s+class="entry-title"[^>]*>(.*?)</h2>', listing, re.S | re.I):
        link = re.fullmatch(r'\s*<a\s+href="([^"]+)"\s*>([^<]+)</a>\s*', heading, re.S | re.I)
        if not link or not re.fullmatch(
                r"https://www\.hidro\.ro/bulletin/(?:selecteaza-)?"
                r"diagnoza-si-prognoza-hidrologica-pentru-dunare-[a-z0-9-]{1,168}/",
                link[1]):
            raise ValueError("link zilnic INHGA nevalid")
        issue = _inhga_issue(link[2])
        if issue in links or link[1] in links.values():
            raise ValueError("listă zilnică INHGA ambiguă")
        links[issue] = link[1]
    if not links:
        raise RuntimeError("nu găsesc buletine INHGA în listă")
    return links


def _inhga_daily_article(url, issue):
    html = http_get(url, timeout=INHGA_HTTP_TIMEOUT_S, same_host=True)
    headings = re.findall(r'<h1\b[^>]*>(.*?)</h1>', html, re.S | re.I)
    articles = re.findall(r'<article\b[^>]*>(.*?)</article>', html, re.S | re.I)
    if len(headings) != 1 or len(articles) != 1 or _inhga_issue(headings[0]) != issue:
        raise ValueError("pagina INHGA nu confirmă ziua cerută")
    titles = re.findall(r'<span\s+class="entry-title"[^>]*>(.*?)</span>',
                        articles[0], re.S | re.I)
    if len(titles) != 1 or _inhga_issue(titles[0]) != issue:
        raise ValueError("articolul INHGA nu confirmă ziua cerută")
    return articles[0]


def inhga_bulletin():
    def fetch():
        links = _inhga_daily_index(1)
        issue = max(links)
        url = links[issue]
        t = _inhga_text(_inhga_daily_article(url, issue))

        def grab(pattern):
            m = re.search(pattern, t, re.S | re.I)
            return m.group(1) if m else None

        debit, trend = _inhga_bazias_reading(t, "a fost")
        medie = grab(r"media multianuală a lunii \w+\s*\(?\s*([\d.,]+)\s*m")
        prognoza, _ = _inhga_bazias_reading(t, "va fi")

        # paragrafele oficiale integrale (diagnoză + prognoză), fără titluri
        lines = [ln.strip() for ln in t.split("\n") if len(ln.strip()) > 60]
        core, seen = [], set()
        for ln in lines:
            if ln.startswith("Diagnoza și prognoza") or ln in seen:
                continue
            if re.search(r"debit|nivel|Baziaș|Porțile|sector", ln, re.I):
                seen.add(ln)
                core.append(ln)
        core = core[:8]

        # ține seria zilnică la zi fără să depindă de backfill/repornire
        if _num(debit) is not None:
            cache_put(f"inhga_day:{issue}", _num(debit), 10 ** 9)

        return {
            "url": url,
            "data_buletin": issue.isoformat(),
            "debit_bazias_m3s": _num(debit),
            "tendinta": trend,
            "media_multianuala_m3s": _num(medie),
            "prognoza_debit_m3s": _num(prognoza),
            "text_oficial": core,
        }

    # Verificăm de două ori pe oră: suficient de rar pentru sursa oficială,
    # dar fără întârzierea de până la 3 ore a unui buletin nou sau corectat.
    return cached(INHGA_CACHE_KEY, INHGA_CACHE_TTL_S, fetch)


# Prognoza lunară INHGA pentru râurile interioare, restrânsă la sistemele care
# aduc apă în sectorul românesc al Dunării. Nu includem Someș/Mureș/Crișuri/
# Timiș: ele ajung în Dunăre prin Tisa în amonte de Baziaș și aportul lor este
# deja cuprins în debitul de intrare în țară.
INHGA_MONTHLY_LIST = "https://www.hidro.ro/bulletin_type/buletin-hidrologic-lunar/"
INHGA_TRIBUTARIES_CACHE_KEY = "inhga_tributaries:v1"
INHGA_TRIBUTARIES_TTL_S = 6 * 3600
INHGA_MONTHS_RO = {
    "ianuarie": 1, "februarie": 2, "martie": 3, "aprilie": 4,
    "mai": 5, "iunie": 6, "iulie": 7, "august": 8,
    "septembrie": 9, "octombrie": 10, "noiembrie": 11, "decembrie": 12,
}
INHGA_DANUBE_TRIBUTARIES = (
    {"id": "nera", "label": "Nera", "stem": "ner",
     "relation": "upstream_cernavoda"},
    {"id": "cerna", "label": "Cerna", "stem": "cern",
     "relation": "upstream_cernavoda"},
    {"id": "jiu", "label": "Jiu", "stem": "jiu",
     "relation": "upstream_cernavoda"},
    {"id": "olt", "label": "Olt", "stem": "olt",
     "relation": "upstream_cernavoda"},
    {"id": "vedea", "label": "Vedea", "stem": "vede",
     "relation": "upstream_cernavoda"},
    {"id": "arges", "label": "Argeș", "stem": "arges",
     "relation": "upstream_cernavoda"},
    {"id": "ialomita", "label": "Ialomița", "stem": "ialomit",
     "relation": "downstream_cernavoda",
     "caveat": "excepția poate viza numai bazinul superior"},
    {"id": "siret", "label": "Siret", "stem": "siret",
     "relation": "downstream_cernavoda",
     "caveat": "excepția poate viza numai cursul superior"},
    {"id": "prut", "label": "Prut", "stem": "prut",
     "relation": "downstream_cernavoda",
     "caveat": "excepția poate viza numai afluenții Prutului"},
)


def _plain_ro(value):
    value = (html_lib.unescape(value or "").replace("ş", "ș").replace("ţ", "ț")
             .replace("Ş", "Ș").replace("Ţ", "Ț"))
    decomposed = unicodedata.normalize("NFD", value)
    return "".join(ch for ch in decomposed
                   if unicodedata.category(ch) != "Mn").lower()


def _inhga_monthly_latest_url(listing):
    """Selectează primul buletin de prognoză lunară, nu un slug presupus."""
    for article in re.findall(r"<article\b[^>]*>(.*?)</article>", listing,
                              re.S | re.I):
        title_match = re.search(
            r'<h2\b[^>]*class="[^"]*entry-title[^"]*"[^>]*>.*?'
            r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', article, re.S | re.I)
        if not title_match:
            continue
        title = re.sub(r"\s+", " ", _strip_tags(title_match.group(2))).strip()
        plain = _plain_ro(title)
        if "prognoza" in plain and "lunar" in plain:
            return html_lib.unescape(title_match.group(1)), title
    raise RuntimeError("nu găsesc ultima prognoză hidrologică lunară INHGA")


def _band(minimum=None, maximum=None, operator="range"):
    return {"min": minimum, "max": maximum, "operator": operator}


def _parse_inhga_monthly_tributaries(page, url=None, listing_title=None):
    """Extrage intervalele oficiale fără a transforma prognoza în măsurătoare."""
    title_match = re.search(
        r'<span\b[^>]*class="[^"]*entry-title[^"]*"[^>]*>(.*?)</span>',
        page, re.S | re.I)
    title = (re.sub(r"\s+", " ", _strip_tags(title_match.group(1))).strip()
             if title_match else listing_title)
    updated = re.search(r'<span\b[^>]*class="[^"]*updated[^"]*"[^>]*>'
                        r'(\d{4}-\d{2}-\d{2})T', page, re.I)
    if not title or not updated:
        raise RuntimeError("prognoza lunară INHGA nu mai expune titlul și data")

    paragraphs = []
    for raw in re.findall(r"<p\b[^>]*>(.*?)</p>", page, re.S | re.I):
        text = re.sub(r"\s+", " ", _strip_tags(raw)).strip()
        if _plain_ro(text).startswith("in luna ") and "regimul hidrologic" in _plain_ro(text):
            paragraphs.append(text)

    months = []
    for text in paragraphs:
        plain = _plain_ro(text)
        month_match = re.search(
            r"in luna\s+(ianuarie|februarie|martie|aprilie|mai|iunie|iulie|"
            r"august|septembrie|octombrie|noiembrie|decembrie)\s+(20\d{2})",
            plain)
        base_match = re.search(
            r"valori cuprinse intre\s*(\d+)\s*[-–]\s*(\d+)\s*%", plain)
        if not month_match or not base_match:
            raise RuntimeError("formatul intervalelor lunare INHGA s-a schimbat")

        month_name, year_text = month_match.groups()
        base = _band(int(base_match.group(1)), int(base_match.group(2)))
        groups = []
        higher = re.search(
            r"mai mari\s*\((\d+)\s*[-–]\s*(\d+)\s*%\)\s*(.*?)"
            r"(?=\s+(?:si|și|şi)\s+mai mici|\.$)", plain)
        if higher:
            groups.append({
                "kind": "higher",
                "band_pct": _band(int(higher.group(1)), int(higher.group(2))),
                "clause": higher.group(3).strip(" ,"),
            })
        lower = re.search(r"mai mici\s*\(sub\s*(\d+)\s*%\)\s*(.*?)(?=\.$)", plain)
        if lower:
            groups.append({
                "kind": "lower",
                "band_pct": _band(None, int(lower.group(1)), "lt"),
                "clause": lower.group(2).strip(" ,"),
            })

        basins = []
        for spec in INHGA_DANUBE_TRIBUTARIES:
            matches = [group for group in groups
                       if re.search(rf"\b{re.escape(spec['stem'])}\w*",
                                    group["clause"])]
            if len(matches) == 1:
                group = matches[0]
                basin = {**spec, "band_pct": group["band_pct"],
                         "basis": "explicit_" + group["kind"],
                         "official_clause": group["clause"]}
            elif len(matches) > 1:
                basin = {**spec, "band_pct": None, "basis": "mixed",
                         "bands": [group["band_pct"] for group in matches],
                         "official_clause": " · ".join(group["clause"] for group in matches)}
            else:
                basin = {**spec, "band_pct": base, "basis": "general_band",
                         "official_clause": None}
            basin.pop("stem", None)
            basins.append(basin)

        month_num = INHGA_MONTHS_RO[month_name]
        months.append({
            "month": f"{int(year_text):04d}-{month_num:02d}",
            "label": f"{month_name} {year_text}",
            "base_band_pct": base,
            "upstream_cernavoda": [b for b in basins
                                    if b["relation"] == "upstream_cernavoda"],
            "downstream_cernavoda": [b for b in basins
                                      if b["relation"] == "downstream_cernavoda"],
            "official_text": text,
        })

    if not months:
        raise RuntimeError("prognoza lunară INHGA nu conține luni parsabile")
    months.sort(key=lambda item: item["month"])
    return {
        "available": True,
        "url": url,
        "title": title,
        "published": updated.group(1),
        "months": months,
        "parser_version": "inhga-monthly-tributaries-v1",
        "scope": ("numai afluenții principali care intră în sectorul românesc al "
                  "Dunării; sistemele care ajung prin Tisa sunt deja incluse la Baziaș"),
        "limit": ("prognoză oficială în benzi procentuale față de mediile lunare; "
                  "nu este debit măsurat și nu cuantifică aportul fiecărui afluent"),
    }


def inhga_danube_tributaries():
    def fetch():
        listing = http_get(INHGA_MONTHLY_LIST, timeout=INHGA_HTTP_TIMEOUT_S)
        url, listing_title = _inhga_monthly_latest_url(listing)
        # href-ul vine din HTML-ul unui sit WordPress public: fără această
        # barieră, orice ancoră plantată acolo devine un GET făcut de server,
        # inclusiv file:// sau o adresă din rețeaua internă.
        url = _validated_https_url(url, {"www.hidro.ro", "hidro.ro"})
        page = http_get(url, timeout=INHGA_HTTP_TIMEOUT_S)
        return _parse_inhga_monthly_tributaries(page, url, listing_title)

    # Fără stale fallback: un format nou sau un buletin neparsabil devine
    # indisponibil, nu păstrează prognoza lunii trecute ca și cum ar fi curentă.
    return cached(INHGA_TRIBUTARIES_CACHE_KEY, INHGA_TRIBUTARIES_TTL_S,
                  fetch, stale_ok=False)


INHGA_DAILY = ("https://www.hidro.ro/bulletin/diagnoza-si-prognoza-hidrologica-"
               "pentru-dunare-la-intrarea-in-tara-si-pe-sectorul-romanesc-{d}/")


def _parse_inhga_html(html):
    # Același extractor ca buletinul curent: arhiva și ziua curentă nu au voie
    # să citească diferit aceeași pagină.
    debit, _ = _inhga_bazias_reading(_inhga_text(html), "a fost")
    return _num(debit)


def _inhga_day_due(d, hit):
    """Dacă ziua `d` din arhivă trebuie (re)adusă, după rândul ei din cache.

    Un „nu există încă” pentru zilele recente se reîncearcă des (buletinul
    apare pe parcursul zilei); pentru zile vechi, rar."""
    if hit and hit["data"] is not None:
        return False
    recent = (date.today() - d).days <= 3
    return not (hit and hit["age"] < (2 * 3600 if recent else 7 * 86400))


def _inhga_archive_read(d, pages):
    url = INHGA_DAILY.format(d=d.strftime("%d-%m-%Y"))
    try:
        article = _inhga_daily_article(url, d)
    except urllib.error.HTTPError as exc:
        if exc.code != 404 or not 1 <= (date.today() - d).days <= 90:
            raise
        # Indexurile sunt comune întregului lot, inclusiv încercările eșuate.
        for page in range(1, 6):
            if page not in pages:
                pages[page] = None
                pages[page] = _inhga_daily_index(page)
            links = pages[page]
            if not links:
                raise RuntimeError("index INHGA indisponibil")
            if d in links and links[d] != url:
                article = _inhga_daily_article(links[d], d)
                break
            if d >= min(links):
                return None
        else:
            return None
    return _parse_inhga_html(article)


def inhga_bulletin_for(d, *, pages=None):
    """Debitul oficial la Baziaș din buletinul unei zile. None dacă lipsește."""
    key = f"inhga_day:{d.isoformat()}"
    hit = cache_get(key, max_age=10 ** 9)
    if hit and hit["data"] is not None:
        return hit["data"]
    if not _inhga_day_due(d, hit):
        return None
    try:
        debit = _inhga_archive_read(d, {} if pages is None else pages)
    except Exception:
        debit = None
    # O citire întârziată nu trebuie să înlocuiască o măsurătoare tocmai
    # salvată de buletinul curent. Condiția se verifică în aceeași scriere.
    with _db_lock, _db() as conn:
        conn.execute(
            "INSERT INTO cache(key, fetched_at, ttl, payload) VALUES(?, ?, ?, ?) "
            "ON CONFLICT(key) DO UPDATE SET fetched_at=excluded.fetched_at, "
            "ttl=excluded.ttl, payload=excluded.payload WHERE cache.payload='null'",
            (key, time.time(), 10 ** 9, json.dumps(debit)))
        row = conn.execute("SELECT payload FROM cache WHERE key=?", (key,)).fetchone()
        return json.loads(row[0])


def inhga_series(days=90):
    """Seria debitului oficial la Baziaș, din buletinele arhivate (doar din
    cache — umplerea o face warmup-ul, ca să nu blocheze cererile).
    O singură interogare SQL, nu una pe zi."""
    prag = (date.today() - timedelta(days=days)).isoformat()
    with _db_lock, _db() as conn:
        rows = conn.execute(
            "SELECT key, payload FROM cache "
            "WHERE key LIKE 'inhga_day:%' AND key >= ?",
            (f"inhga_day:{prag}",)).fetchall()
    out = []
    for k, payload in rows:
        val = json.loads(payload)
        if val is not None:
            out.append({"date": k.split(":", 1)[1], "debit_m3s": val})
    out.sort(key=lambda r: r["date"])
    return out


def inhga_backfill(days=90, pause=0.25):
    """Aduce buletinele lipsă din ultimele N zile (rulează în fundal).

    Un eșec cache-uit este un rând non-nul cu `data: None`; testul „există
    rând” îl sărea pentru totdeauna. Decizia e cea din `inhga_bulletin_for`."""
    today = date.today()
    pages = {}
    for i in range(days + 1):
        d = today - timedelta(days=i)
        if _inhga_day_due(d, cache_get(f"inhga_day:{d.isoformat()}", max_age=10 ** 9)):
            inhga_bulletin_for(d, pages=pages)
            time.sleep(pause)


# ---------------------------------------------------------- RHMZ Serbia ----
# „Actual hydrological data" — tabel zilnic (ora 10 locală) cu toate stațiile,
# inclusiv Dunărea din Serbia până la Prahovo (aval de Porțile de Fier II):
# nivel (cm), variație (cm), debit (m³/s), temperatura apei. Site-ul are lanț
# TLS-ul este verificat normal. Dacă lanțul oficial se strică din nou, fetch-ul
# eșuează și cached() poate servi explicit copia stale; nu coborâm transportul
# la insecure și nu transformăm o problemă TLS într-o observație aparent validă.

HIDMET_URL = "https://www.hidmet.gov.rs/eng/osmotreni/stanje_voda.php"


def hidmet_report():
    def fetch():
        html = http_get(HIDMET_URL)
        observed_day = re.search(
            r"Hydrological data:.*?(\d{2}\.\d{2}\.\d{4})", html, re.S | re.I)
        observed_time = re.search(
            r"time:(?:&nbsp;|\s)*(\d{1,2}:\d{2}).*?"
            r"\((\d{1,2}:\d{2}) UTC\)", html, re.S | re.I)
        observed_date = None
        observation_time = None
        if observed_day and observed_time:
            try:
                observed_date = datetime.strptime(
                    observed_day.group(1), "%d.%m.%Y").date().isoformat()
                hour, minute = observed_time.group(1).split(":", 1)
                local_time = f"{int(hour):02d}:{minute}"
                observation_time = datetime.fromisoformat(
                    f"{observed_date}T{local_time}:00").replace(
                        tzinfo=ZoneInfo("Europe/Belgrade")).isoformat()
            except ValueError:
                observed_date = observation_time = None
        rows = re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S | re.I)
        out = []
        for row in rows:
            if "DUNAV" not in row:
                continue
            row = re.sub(r"<!--.*?-->", "", row, flags=re.S)
            name_m = re.search(r'prognoza\.php\?hm_id=\d+">([^<]+)</a>', row)
            if not name_m:
                continue
            cells = [re.sub(r"<[^>]+>", "", c).replace("&nbsp;", " ").strip()
                     for c in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)]

            def num_at(idx):
                if len(cells) < abs(idx):
                    return None
                c = cells[idx].replace(" ", "")
                return (float(c.replace(",", "."))
                        if re.fullmatch(r"-?\d+(?:[.,]\d+)?", c) else None)

            tend_m = re.search(r'tendencije/(stag|rast|opad)\.gif', row)
            tend = {"stag": "staționar", "rast": "creștere",
                    "opad": "scădere"}.get(tend_m.group(1) if tend_m else "", None)
            # numărul de celule-link variază; ultimele 5 coloane sunt fixe:
            # nivel, variație, debit ("*" = nepublicat), temperatură, tendință
            out.append({
                "statie": name_m.group(1).strip().title(),
                "tendinta": tend,
                "nivel_cm": num_at(-5),
                "variatie_cm": num_at(-4),
                "debit_m3s": num_at(-3),
                "temp_apa_c": num_at(-2),
            })
        if not out:
            raise RuntimeError("tabelul RHMZ nu conține stații de pe Dunăre "
                               "(structura paginii s-a schimbat?)")
        payload = {
            "url": HIDMET_URL,
            "data": observed_date,
            "observation_time": observation_time,
            "statii": out,
            "transport_verified": True,
        }
        daily_snapshot("rhmz", payload)
        return payload

    return cached("hidmet:v3", 3600, fetch)


# ------------------------------------------------------ Hydroinfo Hungary ---
# Serviciul Hidrologic Național al Ungariei (OVF) publică zilnic, într-un
# singur tabel, niveluri, debite și temperaturi de-a lungul Dunării. Este
# deosebit de util pentru debitele MĂSURATE din sectorul maghiar, unde
# DanubeSTREAM oferă în principal cote.

HYDROINFO_URL = "https://www.hydroinfo.hu/tables/eng/dunhif.html"
HYDROINFO_PROFILE_KM = {
    "Budapest": 1647,
    "Mohács": 1447,
}


def _parse_hydroinfo_html(page):
    observed = re.search(r"Observed on:\s*([^<]+)", page, re.I)
    observed_iso = None
    if observed:
        try:
            observed_iso = datetime.strptime(
                re.sub(r"\s+", " ", observed.group(1)).strip(), "%d %B %Y"
            ).date().isoformat()
        except ValueError:
            pass

    out = []
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = []
        for cell in re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I):
            value = html_lib.unescape(re.sub(r"<[^>]+>", " ", cell))
            cells.append(re.sub(r"\s+", " ", value).strip())
        if len(cells) != 10 or cells[2].lower() != "danube":
            continue

        def number(value):
            if value in ("", "//"):
                return None
            try:
                return float(value.replace(",", "."))
            except ValueError:
                return None

        name = cells[1]
        out.append({
            "cod": cells[0],
            "statie": name,
            "data": observed_iso,
            "nivel_cm": number(cells[5]),
            "variatie_cm": number(cells[6]),
            "debit_m3s": number(cells[7]),
            "temp_apa_c": number(cells[8]),
            "km": HYDROINFO_PROFILE_KM.get(name),
        })
    return out


def hydroinfo_danube():
    def fetch():
        out = _parse_hydroinfo_html(http_get(HYDROINFO_URL, timeout=40))
        if len(out) < 20:
            raise RuntimeError(f"doar {len(out)} stații Dunăre în Hydroinfo — "
                               "structura paginii s-a schimbat?")
        daily_snapshot("hydroinfo", out)
        return {"url": HYDROINFO_URL, "statii": out}

    return cached("hydroinfo", 3600, fetch)


# --------------------------------------------------------- DanubeHIS/ICPDR --
# Tabelul public DanubeHIS oferă valorile curente normalizate fără autentificare;
# doar exporturile WaterML/CSV/XLS cer cont. Pentru Ungaria, furnizorul din
# spatele ambelor căi este OVF, deci aceasta este o cale alternativă de livrare,
# nu o măsurătoare independentă de Hydroinfo.

DANUBEHIS_HU_DANUBE_Q = (
    "https://www.danubehis.org/time-series/stations/Q?country=HU&river=Danube"
)
DANUBEHIS_PROFILE_KM = {"Budapest": 1647, "Mohács": 1447}
DANUBEHIS_RO_TRIBUTARY_SECTIONS = (
    {
        "river_id": "jiu", "river": "Jiu", "station": "Podari",
        "code": "RO42231_HYDRO", "relation": "upstream_cernavoda",
        "lat": 44.25940, "lon": 23.78590,
        "coverage": "secțiune pe Jiu; nu include aporturile dintre Podari și Dunăre",
    },
    {
        "river_id": "olt", "river": "Olt", "station": "Hoghiz",
        "code": "RO42309_HYDRO", "relation": "upstream_cernavoda",
        "lat": 45.99220, "lon": 25.30080,
        "coverage": "secțiune pe Oltul superior; nu reprezintă aportul total al Oltului la Dunăre",
    },
    {
        "river_id": "vedea", "river": "Vedea", "station": "Alexandria",
        "code": "RO42471_HYDRO", "relation": "upstream_cernavoda",
        "lat": 43.98710, "lon": 25.31880,
        "coverage": "secțiune pe Vedea; nu include bazinul din aval până la confluență",
    },
    {
        "river_id": "siret", "river": "Siret", "station": "Drăgești",
        "code": "RO42708_HYDRO", "relation": "downstream_cernavoda",
        "lat": 46.72400, "lon": 26.94450,
        "coverage": "secțiune interioară pe Siret; nu reprezintă aportul total la Dunăre",
    },
    {
        "river_id": "prut", "river": "Prut", "station": "Rădăuți-Prut",
        "code": "RO42945_HYDRO", "relation": "downstream_cernavoda",
        "lat": 48.22850, "lon": 26.81840,
        "coverage": "secțiune pe Prutul superior; nu reprezintă aportul total la Dunăre",
    },
)
DANUBEHIS_RO_TRIBUTARY_MISSING = ("nera", "cerna", "arges", "ialomita")


def _parse_danubehis_current(page):
    out = []
    for row in re.findall(
            r'<tr[^>]*class="[^"]*\bsync-id-id\b[^"]*"[^>]*>(.*?)</tr>',
            page, re.S | re.I):
        raw_cells = re.findall(r"<td([^>]*)>(.*?)</td>", row, re.S | re.I)
        if len(raw_cells) < 5:
            continue
        cells = []
        for _, body in raw_cells:
            text = html_lib.unescape(re.sub(r"<[^>]+>", " ", body))
            cells.append(re.sub(r"\s+", " ", text).strip())

        name = re.sub(r"\s+HU$", "", cells[0]).strip()
        link = re.search(r'href="/results/([^?"/]+)', row, re.I)
        try:
            value = float(cells[3].replace(",", "."))
            observed_day = datetime.strptime(cells[2], "%d.%m.%Y").date().isoformat()
        except (ValueError, IndexError):
            continue

        observed_utc = None
        sort_value = re.search(r'data-sort-value="(\d{9,})"', raw_cells[2][0])
        if sort_value:
            try:
                observed_utc = datetime.fromtimestamp(
                    int(sort_value.group(1)), timezone.utc
                ).isoformat()
            except (ValueError, OSError, OverflowError):
                pass
        out.append({
            "cod": link.group(1) if link else None,
            "statie": name,
            "tara": "HU",
            "data": observed_day,
            "masurat_utc": observed_utc,
            "debit_m3s": value,
            "km": DANUBEHIS_PROFILE_KM.get(name),
        })
    return out


def danubehis_danube():
    def fetch():
        out = _parse_danubehis_current(
            http_get(DANUBEHIS_HU_DANUBE_Q, timeout=45)
        )
        if len(out) < 8:
            raise RuntimeError(f"doar {len(out)} debite Dunăre în DanubeHIS — "
                               "structura paginii s-a schimbat?")
        daily_snapshot("danubehis", out)
        return {
            "url": DANUBEHIS_HU_DANUBE_Q,
            "furnizor_date": "OVF via ICPDR DanubeHIS",
            "independent_de_hydroinfo": False,
            "statii": out,
        }

    return cached("danubehis:hu-danube-q:v1", 3600, fetch)


def _parse_danubehis_q_chart(page):
    """Extrage seria publică din graficul DanubeHIS, fără export/autentificare."""
    chart_tag = next((tag for tag in re.findall(r"<div\b[^>]*>", page, re.S | re.I)
                      if 'id="hydro_results__attachment_chart_Q"' in tag), None)
    if not chart_tag:
        raise RuntimeError("graficul Q DanubeHIS nu mai este expus în pagină")
    attr = re.search(r'data-chart="([^"]+)"', chart_tag, re.S | re.I)
    if not attr:
        raise RuntimeError("graficul Q DanubeHIS nu mai expune date-chart")
    try:
        chart = json.loads(html_lib.unescape(attr.group(1)))
        raw = chart["series"][0]["data"]
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError("schema graficului Q DanubeHIS s-a schimbat") from exc

    # Seria românească este în mod uzual un instantaneu pe zi. Dacă furnizorul
    # trimite mai multe valori în aceeași zi, păstrăm ultima, fără a o transforma
    # în medie zilnică și fără a integra artificial un volum.
    by_day = {}
    for item in raw:
        if not isinstance(item, list) or len(item) < 2:
            continue
        try:
            # Ziua se stabilește în ora României, ca orice altă noțiune de „zi
            # curentă" din aplicație: în UTC, o valoare de seara ar cădea în
            # ziua următoare vara.
            stamp = datetime.fromtimestamp(float(item[0]) / 1000, ROMANIA_TZ)
            value = float(item[1])
        except (TypeError, ValueError, OSError, OverflowError):
            continue
        day = stamp.date().isoformat()
        if day not in by_day or stamp > by_day[day][0]:
            by_day[day] = (stamp, value)
    return [{"date": day, "value_m3s": round(by_day[day][1], 3)}
            for day in sorted(by_day)]


def _danubehis_ro_section_stats(spec, page, as_of):
    series = [item for item in _parse_danubehis_q_chart(page)
              if item["date"] <= as_of.isoformat()]
    current = [item for item in series if item["date"].startswith(f"{as_of.year}-")]
    if not current:
        raise RuntimeError(f"nicio valoare {as_of.year} pentru {spec['station']}")
    latest = current[-1]
    latest_day = date.fromisoformat(latest["date"])
    ytd_start = date(as_of.year, 1, 1)
    expected_ytd = (latest_day - ytd_start).days + 1
    current_month = [item for item in current
                     if item["date"].startswith(latest_day.strftime("%Y-%m"))]
    previous = [item for item in series
                if item["date"].startswith(f"{as_of.year - 1}-")
                and item["date"][5:] <= latest["date"][5:]]
    try:
        previous_cutoff = latest_day.replace(year=as_of.year - 1)
    except ValueError:  # 29 februarie într-un an urmat de un an nebisect
        previous_cutoff = date(as_of.year - 1, 2, 28)
    expected_previous = (previous_cutoff - date(as_of.year - 1, 1, 1)).days + 1

    def summary(items, expected_days):
        values = [item["value_m3s"] for item in items]
        if not values:
            return None
        return {
            "median_m3s": round(median(values), 2),
            "min_m3s": round(min(values), 2),
            "max_m3s": round(max(values), 2),
            "days": len(items),
            "expected_days": expected_days,
            "coverage_pct": round(100 * len(items) / expected_days, 1)
            if expected_days else None,
        }

    ytd = summary(current, expected_ytd)
    prev = summary(previous, expected_previous)
    return {
        **spec,
        "available": True,
        "latest": latest,
        "lag_days": (as_of - latest_day).days,
        "ytd": ytd,
        "current_month": {
            "month": latest_day.strftime("%Y-%m"),
            **(summary(current_month, latest_day.day) or {}),
        },
        "previous_year_same_window": ({
            "year": as_of.year - 1,
            **prev,
            "median_change_pct": round(
                100 * (ytd["median_m3s"] - prev["median_m3s"])
                / prev["median_m3s"], 1)
            if prev and prev["median_m3s"] else None,
        } if prev else None),
        "url": (f"https://www.danubehis.org/results/{spec['code']}?"
                "symbol%5BQ%5D=Q"),
    }


def danubehis_romanian_tributaries():
    """Statistici descriptive pentru secțiunile românești cu Q public.

    Nu însumăm secțiunile și nu estimăm volumul intrat în Dunăre: DanubeHIS
    publică aici debit instantaneu brut, iar secțiunile nu sunt toate la gurile
    de vărsare și nu acoperă toate cele nouă sisteme selectate.
    """
    as_of = date.today()
    start = date(as_of.year - 1, 1, 1).strftime("%d.%m.%Y")
    end = as_of.strftime("%d.%m.%Y")

    def fetch_one(spec):
        query = urllib.parse.urlencode({
            "symbol[Q]": "Q", "time_from": start, "time_to": end,
        })
        page = http_get(
            f"https://www.danubehis.org/results/{spec['code']}?{query}",
            timeout=50)
        return _danubehis_ro_section_stats(spec, page, as_of)

    def fetch():
        from concurrent.futures import ThreadPoolExecutor, as_completed
        rows, errors = [], {}
        with ThreadPoolExecutor(max_workers=len(DANUBEHIS_RO_TRIBUTARY_SECTIONS)) as pool:
            futures = {pool.submit(fetch_one, spec): spec
                       for spec in DANUBEHIS_RO_TRIBUTARY_SECTIONS}
            for future in as_completed(futures):
                spec = futures[future]
                try:
                    rows.append(future.result())
                except Exception as exc:
                    errors[spec["river_id"]] = public_error(exc)
        order = {spec["river_id"]: i
                 for i, spec in enumerate(DANUBEHIS_RO_TRIBUTARY_SECTIONS)}
        rows.sort(key=lambda item: order[item["river_id"]])
        if not rows:
            raise RuntimeError("nicio secțiune românească DanubeHIS nu a răspuns")
        return {
            "available": True,
            "as_of": as_of.isoformat(),
            "provider": "NIHWM/INHGA via ICPDR DanubeHIS",
            "source_url": "https://www.danubehis.org/time-series/stations/Q?country=RO",
            "sections": rows,
            "failed_sections": errors,
            "missing_systems": list(DANUBEHIS_RO_TRIBUTARY_MISSING),
            "kind": "debit instantaneu brut la secțiuni hidrometrice",
            "scope": ("statistici descriptive de la 1 ianuarie și pentru luna curentă; "
                      "secțiuni parțiale, nu aport total la Dunăre"),
            "limit": ("date operaționale brute, neverificate; valorile sunt instantanee, "
                      "nu medii zilnice, nu se integrează în km³ și nu se însumează între râuri"),
        }

    return cached(f"danubehis:ro-tributaries:v1:{as_of.year}", 6 * 3600, fetch)


def _glofas_tributary_climate_summary(spec, payload, as_of, window=7):
    """Context climatic intern modelului, fără amestec cu debitul măsurat."""
    # Răspunsul multi-punct e împerecheat pozițional cu lista cerută: o
    # reordonare ar lipi tăcut percentila Jiului de Olt. Verificăm că celula
    # întoarsă e într-adevăr cea cerută — eroare de proveniență la nivel de râu.
    for axis, asked in (("latitude", spec["lat"]), ("longitude", spec["lon"])):
        got = payload.get(axis)
        if not isinstance(got, (int, float)) or abs(got - asked) > 0.2:
            raise RuntimeError(
                f"GloFAS a întors altă celulă pentru {spec['station']} ({axis})")
    daily = payload.get("daily") or {}
    values = {
        stamp: value for stamp, value in zip(
            daily.get("time") or [], daily.get("river_discharge") or [])
        if value is not None and stamp <= as_of.isoformat()
    }
    current_dates = sorted(
        stamp for stamp in values if stamp.startswith(f"{as_of.year}-"))
    if not current_dates:
        raise RuntimeError(f"GloFAS fără valoare {as_of.year} pentru {spec['station']}")
    latest_date = current_dates[-1]
    target_mmdd = latest_date[5:]

    by_mmdd = {}
    for stamp, value in values.items():
        year = int(stamp[:4])
        mmdd = stamp[5:]
        if year >= as_of.year or mmdd == "02-29":
            continue
        by_mmdd.setdefault(mmdd, []).append((year, value))
    mmdds = sorted(by_mmdd)
    if target_mmdd not in by_mmdd or not mmdds:
        raise RuntimeError(f"GloFAS fără referință calendaristică pentru {spec['station']}")
    idx = mmdds.index(target_mmdd)
    reference_pairs = []
    for offset in range(-window, window + 1):
        reference_pairs.extend(by_mmdd[mmdds[(idx + offset) % len(mmdds)]])
    reference = [value for _, value in reference_pairs]
    reference_years = {year for year, _ in reference_pairs}
    if len(reference) < 20 * (2 * window + 1):
        raise RuntimeError(f"referință GloFAS prea scurtă pentru {spec['station']}")

    current_value = values[latest_date]
    climate_median = median(reference)
    percentile = 100 * sum(value <= current_value for value in reference) / len(reference)
    return {
        "river_id": spec["river_id"],
        "river": spec["river"],
        "station": spec["station"],
        "model_date": latest_date,
        "model_m3s": round(current_value, 2),
        "percentile": round(percentile, 1),
        "climate_median_m3s": round(climate_median, 2),
        "deviation_pct": (round(100 * (current_value - climate_median)
                                / climate_median, 1) if climate_median else None),
        "reference_samples": len(reference),
        "reference_years": len(reference_years),
        "reference_period": {
            "start": min(reference_years), "end": max(reference_years),
        },
        "calendar_window_days": window,
        "station_coordinates": {"lat": spec["lat"], "lon": spec["lon"]},
        "model_cell": {
            "lat": payload.get("latitude"), "lon": payload.get("longitude"),
        },
    }


def glofas_romanian_tributary_climatology():
    """Climatologie modelată multidecenală la cele cinci secțiuni RO.

    Valoarea GloFAS curentă este comparată exclusiv cu istoricul aceluiași
    model și aceleiași celule. Nu calibrăm măsurătoarea DanubeHIS cu modelul.
    """
    as_of = date.today() - timedelta(days=1)

    def fetch():
        rows = _flood_multi_call(
            DANUBEHIS_RO_TRIBUTARY_SECTIONS,
            {"start_date": "1991-01-01", "end_date": as_of.isoformat()},
        )
        sections = [
            _glofas_tributary_climate_summary(spec, payload, as_of)
            for spec, payload in zip(DANUBEHIS_RO_TRIBUTARY_SECTIONS, rows)
        ]
        reference_start = min(
            section["reference_period"]["start"] for section in sections)
        reference_end = max(
            section["reference_period"]["end"] for section in sections)
        return {
            "available": True,
            "as_of": as_of.isoformat(),
            "source": "GloFAS v4 / Copernicus CEMS via Open-Meteo Flood API",
            "source_url": "https://open-meteo.com/en/docs/flood-api",
            "kind": "climatologie modelată la celula secțiunii",
            "requested_start": 1991,
            "reference": (f"{reference_start}–{reference_end}, "
                          "fereastră calendaristică ±7 zile"),
            "sections": sections,
            "limit": ("percentila descrie valoarea GloFAS față de istoricul aceluiași "
                      "model; nu este percentila debitului măsurat, nu corectează biasul "
                      "local și nu transformă secțiunea în aport total la Dunăre"),
        }

    return cached(f"glofas:ro-tributary-climate:v2:{as_of.year}",
                  24 * 3600, fetch)


# ------------------------------------------------ Copernicus drought/EDO --
# EDO publică hărți OGC WMS. Le folosim numai drept context spațial datat;
# nu extragem valori din culorile PNG și nu le introducem în verdicte.

EDO_WMS = "https://drought.emergency.copernicus.eu/api/wms"
EDO_WMS_PAGE = "https://drought.emergency.copernicus.eu/data/wms-service"
EDO_CADENCE_DAYS = 10
# Două decade complete plus o zi pentru publicare/fus orar.  O întârziere mai
# mare nu înseamnă că transportul a eșuat, ci că produsul oficial este vechi.
EDO_MAX_AGE_DAYS = 2 * EDO_CADENCE_DAYS + 1
EDO_MAP_SPECS = {
    "cdi": {
        "layer": "cdiad",
        "title": "Combined Drought Indicator v4.1",
        "tip": "indicator compozit pentru secetă agricolă",
    },
    "soil": {
        "layer": "smian",
        "title": "Soil Moisture Anomaly",
        "tip": "anomalie modelată a umidității solului",
    },
}


_EDO_DAY_RE = re.compile(r"\d{4}-\d{2}-\d{2}")
_EDO_ALLOWED_DOCTYPE_RE = re.compile(
    r"<!DOCTYPE\s+WMT_MS_Capabilities\s+SYSTEM\s+"
    r"[\"']http://schemas\.opengis\.net/wms/1\.1\.1/"
    r"WMS_MS_Capabilities\.dtd[\"']\s*"
    r"(?:\[\s*<!ELEMENT\s+VendorSpecificCapabilities\s+EMPTY\s*>\s*\]\s*)?>",
    re.I | re.S,
)


def _parse_edo_status(capabilities, service_page=""):
    # EDO a început să includă declarația DTD standard WMS 1.1.1 în august
    # 2026. O eliminăm înainte de ElementTree, dar numai dacă se potrivește
    # exact cu DTD-ul OGC cunoscut și cu singura declarație internă benignă.
    # Orice alt DOCTYPE (în special unul cu ENTITY) rămâne respins.
    marker = re.search(r"<!DOCTYPE", capabilities[:4096], re.I)
    if marker:
        allowed = _EDO_ALLOWED_DOCTYPE_RE.match(capabilities, marker.start())
        if not allowed:
            raise RuntimeError("XML respins: declarație DTD neașteptată")
        capabilities = capabilities[:allowed.start()] + capabilities[allowed.end():]
    root = ET.fromstring(capabilities)
    by_layer = {}
    for layer in root.iter("Layer"):
        name = layer.findtext("Name")
        if not name:
            continue
        extent = next((e for e in layer.findall("Extent")
                       if e.attrib.get("name") == "time"), None)
        latest = None
        if extent is not None and extent.text:
            parts = extent.text.strip().split("/")
            candidate = parts[1] if len(parts) >= 2 else parts[0]
            # Valoarea ajunge în cheia de cache; fără această formă fixă, un
            # upstream care variază șirul TIME creează un rând nou la fiecare
            # reîmprospătare, fiecare cu un PNG base64 în el.
            latest = candidate if _EDO_DAY_RE.fullmatch(candidate or "") else None
        by_layer[name] = latest

    out = {}
    for public_name, spec in EDO_MAP_SPECS.items():
        layer_name = spec["layer"]
        # Pagina oficială de serviciu expune explicit data folosită de
        # exemplul curent; poate fi mai proaspătă decât cache-ul Capabilities.
        current = re.search(
            rf"LAYERS={re.escape(layer_name)}[^\"']*?TIME=(\d{{4}}-\d{{2}}-\d{{2}})",
            service_page, re.I,
        )
        out[public_name] = {
            **spec,
            "data": current.group(1) if current else by_layer.get(layer_name),
        }
    if any(not item["data"] for item in out.values()):
        raise RuntimeError("datele straturilor EDO nu au putut fi determinate")
    return out


def edo_status():
    def fetch():
        qs = urllib.parse.urlencode({
            "SERVICE": "WMS", "REQUEST": "GetCapabilities", "VERSION": "1.1.1"
        })
        capabilities = http_get(f"{EDO_WMS}?{qs}", timeout=45)
        service_page = http_get(EDO_WMS_PAGE, timeout=45)
        layers = _parse_edo_status(capabilities, service_page)
        for layer in layers.values():
            age = max(0, (date.today() - date.fromisoformat(layer["data"])).days)
            layer["vechime_zile"] = age
            layer["cadenta_zile"] = EDO_CADENCE_DAYS
            layer["recent"] = age <= EDO_MAX_AGE_DAYS
        return {
            "url": EDO_WMS_PAGE,
            "bbox": [8, 42, 30, 50],
            "straturi": layers,
            "source_fresh": all(layer["recent"] for layer in layers.values()),
            "freshness_max_days": EDO_MAX_AGE_DAYS,
            "nota": "context spațial Copernicus; nu intră în verdictele automate",
        }

    return cached("edo:status:v2", 6 * 3600, fetch)


def edo_map(kind):
    if kind not in EDO_MAP_SPECS:
        raise KeyError("strat EDO necunoscut")
    status = edo_status()["data"]
    layer = status["straturi"][kind]
    observation_day = layer["data"]

    def fetch():
        qs = urllib.parse.urlencode({
            "SERVICE": "WMS", "VERSION": "1.1.1", "REQUEST": "GetMap",
            "LAYERS": layer["layer"], "STYLES": "", "SRS": "EPSG:4326",
            "BBOX": ",".join(str(v) for v in status["bbox"]),
            "WIDTH": 1100, "HEIGHT": 400, "FORMAT": "image/png",
            "TRANSPARENT": "TRUE", "TIME": observation_day,
        }, safe=",")
        raw = http_get(f"{EDO_WMS}?{qs}", timeout=60, binary=True)
        if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) < 1000:
            raise RuntimeError("EDO nu a returnat o hartă PNG validă")
        return {
            "png_base64": base64.b64encode(raw).decode("ascii"),
            "data": observation_day,
            "layer": layer["layer"],
        }

    return cached(f"edo:map:v1:{kind}:{observation_day}", 6 * 3600, fetch)


# ------------------------------------------------------------- AFDJ RO -----
# Administrația Fluvială a Dunării de Jos (Galați) — cotele oficiale ale
# Dunării pe sectorul românesc, flux XML public, actualizat zilnic.

AFDJ_XML = "https://afdj.ro/ro/tabel_cotele_dunarii/xml"


def afdj_cote():
    def fetch():
        xml = http_get(AFDJ_XML)
        items = re.findall(r"<item key=\"\d+\">(.*?)</item>", xml, re.S)
        out = []
        for it in items:
            def fld(name):
                m = re.search(rf"<{name}><value>([^<]*)</value>", it)
                return m.group(1) if m else None

            title = fld("title")
            if not title:
                continue
            cota = fld("field_cota")
            upd = fld("field_field_data_actualiz_cote")
            out.append({
                "statie": title.strip(),
                "cota_cm": float(cota) if cota not in (None, "") else None,
                "variatie_cm": _num_or_none(fld("field_variatia")),
                "temp_apa_c": _num_or_none(fld("field_temperatura_masurata")),
                "km": _num_or_none(fld("field_km")),
                "actualizat": upd,
                "tendinte_cm": {
                    f"{h}h": _num_or_none(fld(f"field_tendinta_{h}h"))
                    for h in (24, 48, 72, 96, 120)
                },
            })
        if not out:
            raise RuntimeError("fluxul XML AFDJ nu conține stații")
        out.sort(key=lambda s: -(s["km"] or 0))
        daily_snapshot("afdj", out)
        return {"url": AFDJ_XML,
                "pagina": "https://www.afdj.ro/ro/cotele-dunarii",
                "statii": out}

    return cached("afdj", 3600, fetch)


def _num_or_none(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


# -------------------------------------------------- ENTSO-E (opțional) -----
# Producția orară pe unități la Porțile de Fier I/II (proxy oficial pentru
# activitatea turbinelor). Necesită token gratuit: transparency.entsoe.eu →
# cont → Web API Security Token, apoi export ENTSOE_TOKEN=...

ENTSOE_URL = "https://web-api.tp.entsoe.eu/api"


def entsoe_irongates():
    token = os.environ.get("ENTSOE_TOKEN", "").strip()
    if not token:
        return {"activ": False,
                "motiv": "Integrarea ENTSO-E nu este activată pe această "
                         "instanță; producția pe unități la PF I/II nu este "
                         "disponibilă aici."}

    def fetch():
        now = datetime.now(timezone.utc)
        start = (now - timedelta(days=2)).strftime("%Y%m%d%H00")
        end = now.strftime("%Y%m%d%H00")
        units = []
        # partea românească (Hidroelectrica) + partea sârbească (EPS)
        for domain in ("10YRO-TEL------P", "10YCS-SERBIATSOV"):
            qs = urllib.parse.urlencode({
                "securityToken": token, "documentType": "A73",
                "processType": "A16", "in_Domain": domain,
                "periodStart": start, "periodEnd": end,
            })
            try:
                xml = http_get(f"{ENTSOE_URL}?{qs}", timeout=60)
            except Exception:
                continue
            for ts in re.findall(r"<TimeSeries>(.*?)</TimeSeries>", xml, re.S):
                name = re.search(r"<name>([^<]+)</name>", ts)
                if not name or not re.search(
                        r"portile|iron\s*gate|pdf|p\.?d\.?f|djerdap|derdap|đerdap",
                        name.group(1), re.I):
                    continue
                start_m = re.search(r"<start>([^<]+)</start>", ts)
                points = re.findall(
                    r"<position>(\d+)</position>\s*<quantity>([\d.]+)</quantity>", ts)
                res = re.search(r"<resolution>PT(\d+)M</resolution>", ts)
                units.append({
                    "unitate": name.group(1),
                    "domeniu": "RO" if domain.startswith("10YRO") else "RS",
                    "start": start_m.group(1) if start_m else None,
                    "rezolutie_min": int(res.group(1)) if res else 60,
                    "valori_mw": [(int(p), float(q)) for p, q in points],
                })
        return {"activ": True, "unitati": units}

    return cached("entsoe_pf", 3600, fetch)


# --------------------------------------------- DanubeSTREAM (danubeportal) --
# Portalul administrațiilor de navigație (FAIRway/DanubeSTREAM): mirele de pe
# întreaga Dunăre, toate țările, valori cvasi-orare, înglobate în pagină.

DANUBEPORTAL_URL = "https://www.danubeportal.com/"


def danubeportal_gauges():
    def fetch():
        html = http_get(DANUBEPORTAL_URL, timeout=40)
        m = re.search(r"var gauge = (\[.*?\]);\s*</script>", html, re.S)
        if not m:
            raise RuntimeError("nu găsesc variabila 'gauge' în pagină")
        out = []
        for g in json.loads(m.group(1)):
            if not isinstance(g, dict) or g.get("value") in (None, ""):
                continue
            out.append({
                "tara": (g.get("isrs_code") or "??")[:2],
                "statie": g.get("name"),
                "km": float(g["rkm"]) if g.get("rkm") else None,
                "cota_cm": float(g["value"]),
                "masurat_utc": g.get("measure_date_utc"),
                "fairway": g.get("fairway_name"),
            })
        if len(out) < 20:
            raise RuntimeError(f"doar {len(out)} mire găsite — structura paginii "
                               "s-a schimbat?")
        out.sort(key=lambda x: -(x["km"] or 0))
        daily_snapshot("danubestream", out)
        return {"url": DANUBEPORTAL_URL, "mire": out}

    return cached("danubeportal", 1800, fetch)


# ---------------------------------- avize către navigatori (NtS, oficiale) --
# Aceeași pagină danubeportal conține și „Notices to Skippers" — avizele
# oficiale ale administrațiilor de navigație: restricții, dragaje, niveluri
# scăzute (DECLEV), pe sectoare cu kilometraj precis. Rezultatul practic:
# harta oficială a punctelor critice din albie.

AVIZE_MOTIVE = {
    "DECLEV": "niveluri scăzute", "LIMITA": "restricție", "DREDGE": "dragaj",
    "OBSTRU": "obstacol", "SHALLO": "apă mică", "WORK": "lucrări",
    "LOCRUL": "lucrări ecluză", "CHGMAR": "semnalizare modificată",
    "SOUND": "sondaje", "INFSER": "informare", "WERMCO": "comunicat meteo",
}
AVIZE_PRIORITARE = ("DECLEV", "SHALLO", "LIMITA", "OBSTRU", "DREDGE")


def _isrs_km(code):
    # formatul ISRS: ...țară+secțiune+obiect+HHHHH — ultimele 5 cifre sunt
    # hectometrii kilometrajului fluvial
    m = re.search(r"(\d{5})$", code or "")
    return round(int(m.group(1)) / 10, 1) if m else None


def danubeportal_avize():
    def fetch():
        html = http_get(DANUBEPORTAL_URL, timeout=40)
        m = re.search(r"var nts_data = (\[.*?\]);\s*(?:var |</script>)", html, re.S)
        if not m:
            raise RuntimeError("nu găsesc nts_data în pagină")
        azi = date.today().isoformat()
        out = []
        prag_vechi = (date.today() - timedelta(days=365)).isoformat()
        for d in json.loads(m.group(1)):
            ds = d.get("date_start") or ""
            if ds > azi:
                continue
            de = d.get("date_end")
            if de and de != "0000-00-00" and de < azi:
                continue
            # avize fără dată de sfârșit, emise acum ani — zgomot rămas în sistem
            if (not de or de == "0000-00-00") and ds < prag_vechi:
                continue
            g = (d.get("geo") or [{}])[0]
            lims = [{"cod": l.get("limitation_code"), "valoare": l.get("value"),
                     "unitate": l.get("unit")}
                    for gg in (d.get("geo") or [])
                    for l in (gg.get("limitation") or [])
                    if l.get("limitation_code")]
            out.append({
                "tara": d.get("country_code"),
                "emitent": d.get("organisation"),
                "numar": d.get("year_number"),
                "motiv_cod": d.get("reason_code"),
                "motiv": AVIZE_MOTIVE.get(d.get("reason_code"),
                                          d.get("reason_code") or "?"),
                "rau": g.get("objname"),
                "km_de_la": _isrs_km(g.get("start")),
                "km_pana_la": _isrs_km(g.get("end")),
                "din": d.get("date_start"), "pana": de,
                "text": re.sub(r"\s+", " ", (d.get("contents") or ""))[:260],
                "limitari": [l for l in lims if l.get("valoare")],
                "prioritar": d.get("reason_code") in AVIZE_PRIORITARE,
            })
        if not out:
            raise RuntimeError("niciun aviz activ — structura s-a schimbat?")
        from collections import Counter
        pe_tari = dict(Counter(a["tara"] for a in out))
        daily_snapshot("avize", {"pe_tari": pe_tari,
                                 "prioritare": sum(1 for a in out if a["prioritar"])})
        out.sort(key=lambda a: (a["tara"] not in ("RO", "BG"),
                                not a["prioritar"], -(a["km_de_la"] or 0)))
        return {"active": len(out), "pe_tari": pe_tari, "avize": out[:60]}

    return cached("avize", 3 * 3600, fetch)
# ------------------- ANAR: acumulări, restricții și resurse de apă --------

ANAR_POSTS_URL = "https://rowater.ro/wp-json/wp/v2/posts"
ANAR_MANAGEMENT_URL = ("https://rowater.ro/activitatea-institutiei/"
                       "departamente/managementul-situatiilor-de-urgenta/")
ANAR_LOOKBACK_DAYS = 120
ANAR_CURRENT_MAX_AGE_DAYS = 14
ANAR_PAGE_SIZE = 100


def _normal_text(value):
    value = unicodedata.normalize("NFKD", value or "")
    return "".join(c for c in value if not unicodedata.combining(c)).lower()


def _anar_number(pattern, text):
    """`_num` elimină TOATE punctele (separator de mii în română). Pe text liber
    de comunicat, „2.4 miliarde" ar deveni 24 — plauzibil și complet greșit.
    Un singur punct urmat de una-două zecimale se citește ca zecimal."""
    match = re.search(pattern, text, re.I)
    if not match:
        return None
    raw = match.group(1)
    if re.fullmatch(r"\d+\.\d{1,2}", raw or ""):
        return float(raw)
    return _num(raw)


def _anar_supply(text):
    """Acceptă o singură evaluare, în propoziția națională întreagă."""
    normalized = _normal_text(text)
    if len(re.findall(r"\b(?:in)?suficient\w*\b", normalized)) != 1:
        return None
    # O virgulă poate ascunde o condiție sau o limitare locală. Începem
    # numai la început de frază, inclusiv pentru formularea din 28 iulie.
    match = re.search(
        r"(?:^|\.\s+)"
        r"(?:nu sunt impuse restrictii in ceea ce priveste "
        r"alimentarea cu apa a populatiei, )?"
        r"(?:coeficientul de umplere )?in principalele 40 de lacuri, "
        r"(?:rezervele de apa sunt in scadere, (?:dar|iar) )?"
        r"(?:volumul|rezervele) de apa "
        r"(?P<verb>(?:nu (?:mai )?)?(?:este|e|sunt)|nefiind|fiind) "
        r"(?:inca )?(?P<insufficient>in)?suficiente?"
        r"(?: pentru (?:alimentarea (?:in sistem centralizat|centralizata)|"
        r"asigurarea fara restrictii a alimentarii cu apa in sistem centralizat))?"
        r"(?=\.(?:\s|$)|$)", normalized)
    if not match:
        return None
    negated = match["verb"].startswith(("nu ", "nefiind"))
    if negated and match["insufficient"]:
        return None
    return not negated and not match["insufficient"]


def _parse_anar_water_resources_posts(posts, today=None):
    """Alege ultimul comunicat național relevant și extrage numai afirmații
    explicite. Absența unei cifre rămâne ``None``; nu o completăm dintr-un
    comunicat mai vechi."""
    today = today or date.today()
    candidates = []
    if not isinstance(posts, list):
        raise RuntimeError("lista de comunicate ANAR nu a putut fi verificată")
    for post in posts:
        try:
            rendered = post["content"]["rendered"]
            title = post["title"]["rendered"]
            published = date.fromisoformat(post["date"][:10])
            if not isinstance(rendered, str) or not isinstance(title, str):
                raise ValueError
        except (KeyError, TypeError, ValueError) as exc:
            raise RuntimeError("format de comunicat ANAR necunoscut") from exc
        if not 0 <= (today - published).days <= ANAR_LOOKBACK_DAYS:
            continue
        text = re.sub(r"\s+", " ", _strip_tags(rendered)).strip()
        normalized = _normal_text(f"{title} {text}")
        score = 0
        for phrase, points in (
            ("principalele 40 de lacuri", 6), ("40 de lacuri", 4),
            ("coeficientul de umplere", 5), ("rezervele de apa", 3),
            ("restrictii", 2), ("debitul minim necesar", 2),
            ("cernavoda", 2), ("dunarii", 1),
        ):
            if phrase in normalized:
                score += points
        # Avertizările punctuale și materialele fără resurse naționale nu sunt
        # transformate într-o situație a țării doar fiindcă menționează apa.
        national = ("40 de lacuri" in normalized or
                    "la nivel national" in normalized or
                    ("dunarii" in normalized and "restrictii" in normalized))
        if score < 4 or not national:
            continue
        candidates.append((published, score, post, text, normalized))

    if not candidates:
        if len(posts) >= ANAR_PAGE_SIZE:
            raise RuntimeError("lista ANAR poate fi incompletă")
        return {
            "available": False, "current": False, "status": "no_bulletin",
            "reason": f"nu am găsit un comunicat național relevant în ultimele {ANAR_LOOKBACK_DAYS} de zile",
            "source_url": ANAR_MANAGEMENT_URL,
        }

    published, _, post, text, normalized = max(candidates,
                                                key=lambda item: (item[0], item[1]))
    age = (today - published).days
    fill_pct = _anar_number(
        r"coeficient(?:ul)?\s+de\s+umplere.{0,140}?([\d]+(?:[.,]\d+)?)\s*%", text)
    volume_billion_m3 = _anar_number(
        r"([\d.,]+)\s*(?:miliarde|mld\.?)[^\n.]{0,20}(?:m[³3]|mc)", text)
    reservoir_count = _anar_number(
        r"(?:principalele\s+)?(\d+)\s+de\s+lacuri", text)
    sections_below_minimum = _anar_number(
        r"(?:in|în)\s+(\d+)\s+(?:dintre\s+acestea\s+)?(?:de\s+)?sec(?:t|ț)iuni[^.]{0,100}"
        r"(?:sub|debit(?:e)?\s+sub)\s+(?:cel\s+)?minim", text)

    drinking_restrictions = None
    if re.search(r"nu\s+sunt\s+impuse\s+restric.{0,80}alimentarea\s+cu\s+ap.{0,30}popula", normalized):
        drinking_restrictions = False
    elif re.search(r"restrict.{0,80}alimentarea\s+cu\s+ap.{0,30}popula", normalized):
        drinking_restrictions = True

    restrictions = []
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        norm_sentence = _normal_text(sentence)
        if ("restrict" in norm_sentence and
                any(term in norm_sentence for term in
                    ("irig", "alimentarea cu apa", "folosinte", "sectorul"))):
            restrictions.append(sentence.strip())

    current = age <= ANAR_CURRENT_MAX_AGE_DAYS
    return {
        "available": True,
        "current": current,
        "status": "current_context" if current else "historical_only",
        "published": published.isoformat(),
        "age_days": age,
        "title": html_lib.unescape(((post.get("title") or {}).get("rendered") or "")),
        "url": post.get("link"),
        "provider": "Administrația Națională Apele Române (ANAR)",
        "reservoirs": {
            "count": int(reservoir_count) if reservoir_count is not None else None,
            "fill_pct": fill_pct,
            "volume_billion_m3": volume_billion_m3,
            "sufficient_for_centralized_supply": _anar_supply(text),
        },
        "restrictions": {
            "drinking_water": drinking_restrictions,
            "official_statements": restrictions[:4],
            "sections_below_minimum": (int(sections_below_minimum)
                                       if sections_below_minimum is not None else None),
        },
        "quantitative_complete": (fill_pct is not None and
                                  volume_billion_m3 is not None),
        "scope": "comunicat național ANAR; nu este o serie zilnică omogenă",
        "limit": ("Valorile sunt folosite drept stare curentă numai maximum "
                  f"{ANAR_CURRENT_MAX_AGE_DAYS} zile. Câmpurile nepublicate rămân lipsă."),
        "management_page_url": ANAR_MANAGEMENT_URL,
    }


def anar_water_resources():
    def fetch():
        start = (date.today() - timedelta(days=ANAR_LOOKBACK_DAYS)).isoformat()
        query = urllib.parse.urlencode({
            "after": f"{start}T00:00:00", "per_page": ANAR_PAGE_SIZE,
            "orderby": "date", "order": "desc",
            "_fields": "id,date,link,title,content",
        })
        posts = http_json(f"{ANAR_POSTS_URL}?{query}", timeout=30, same_host=True)
        parsed = _parse_anar_water_resources_posts(posts)
        if parsed["available"]:
            daily_snapshot("anar_resources", parsed)
        return parsed

    result = cached("anar:water-resources:v2", 3 * 3600, fetch)
    return {**result, "data": anar_at_delivery(result["data"], result["stale"])}


def anar_at_delivery(water, stale):
    """Recalculează și când comunicatul a rămas în raportul România."""
    data = dict(water)
    try:
        age = (date.today() - date.fromisoformat(data["published"])).days
    except (KeyError, TypeError, ValueError):
        age = None
    data["delivery_stale"] = bool(stale or data.get("delivery_stale") or data.get("stale"))
    data["age_days"] = age if age is not None and age >= 0 else None
    data["current"] = (bool(data.get("available")) and not data["delivery_stale"]
                       and age is not None and 0 <= age <= ANAR_CURRENT_MAX_AGE_DAYS)
    if data.get("available"):
        data["status"] = "current_context" if data["current"] else "historical_only"
    return data


# Starea Sistemului Energetic Național, JSON public, fără cont.

SEN_URL = "https://www.transelectrica.ro/sen-filter"

SEN_KEYS = {
    "PROD": "productie_mw", "CONS": "consum_mw", "APE": "hidro_mw",
    "NUCL": "nuclear_mw", "CARB": "carbune_mw", "GAZE": "gaze_mw",
    "EOLIAN": "eolian_mw", "FOTO": "fotovoltaic_mw", "BMASA": "biomasa_mw",
    "SOLD": "sold_mw", "DJER": "linia_djerdap_mw",
    "PANCEVO21": "linia_pancevo1_mw", "PANCEVO22": "linia_pancevo2_mw",
    "KOZL1": "linia_kozlodui1_mw", "KOZL2": "linia_kozlodui2_mw",
}


def sen_live():
    def fetch():
        data = json.loads(http_get(SEN_URL, timeout=20))
        flat = {}
        for item in data:
            flat.update(item)
        out = {}
        for k, name in SEN_KEYS.items():
            v = flat.get(k)
            try:
                out[name] = float(v)
            except (TypeError, ValueError):
                out[name] = None
        out["actualizat"] = flat.get("row1_HARTASEN_DATA")
        # Consumul are un ciclu diurn de aproape 2×. Fără ora capturii,
        # mediana peste fotografii luate la ore diferite amestecă fazele și
        # nimeni nu poate verifica asta ulterior.
        out["snapshot_local_time"] = datetime.now(ROMANIA_TZ).isoformat(
            timespec="minutes")
        daily_snapshot("sen", out)  # ultima valoare a zilei rămâne în arhivă
        return out

    return cached("sen", 300, fetch)


SEN_DAILY_REPORTS_URL = "https://www.transelectrica.ro/web/tel/rapoarte-zilnice"
SEN_DAMAS_REPORTS_URL = ("https://newmarkets.transelectrica.ro/uu-webkit-maing02/"
                         "00121011300000000000000000000100/publicReports")
DAMAS_PUBLIC_REPORT_BASE = (
    "https://newmarkets.transelectrica.ro/usy-durom-publicreportg01/"
    "00121002500000000000000000000100/publicReport")
OPCOM_URL = "https://www.opcom.ro/acasa/ro"
ROMANIA_TZ = ZoneInfo("Europe/Bucharest")


def sen_history_context(min_days=14):
    """Contextul istoric auto-acumulat din același endpoint SEN.

    Nu îl numim climatologie și nu îl folosim pentru comparații până când nu
    există suficiente zile distincte. Sursele oficiale de backfill sunt
    publicate ca legături. Seriile DAMAS integrate separat nu sunt amestecate
    cu aceste fotografii punctuale.
    """
    snapshots = history_snapshots("sen")
    rows = [{"date": item["date"], **(item["data"] or {})} for item in snapshots
            if isinstance(item.get("data"), dict)]
    enough = len(rows) >= min_days
    hours = sorted({row["snapshot_local_time"][11:13] for row in rows
                    if isinstance(row.get("snapshot_local_time"), str)
                    and len(row["snapshot_local_time"]) >= 13})

    def series(name):
        return [float(row[name]) for row in rows
                if isinstance(row.get(name), (int, float))]

    metrics = {}
    for name in ("consum_mw", "productie_mw", "sold_mw", "hidro_mw", "nuclear_mw"):
        values = series(name)
        metrics[name] = {
            "samples": len(values),
            "median": round(median(values), 1) if values else None,
            "min": round(min(values), 1) if values else None,
            "max": round(max(values), 1) if values else None,
        }
    return {
        "available": bool(rows),
        "enough_for_comparison": enough,
        "days": len(rows),
        "minimum_days": min_days,
        "from": rows[0]["date"] if rows else None,
        "to": rows[-1]["date"] if rows else None,
        # Orele la care au fost luate fotografiile: dacă se întind pe mai multe
        # ore, medianele amestecă faze diferite ale ciclului diurn. Publicat ca
        # să fie verificabil, nu ascuns.
        "snapshot_hours": hours,
        "snapshot_hours_span": (int(hours[-1]) - int(hours[0])) if hours else None,
        "metrics": metrics,
        "sources": [
            {"label": "Transelectrica — Rapoarte zilnice", "url": SEN_DAILY_REPORTS_URL,
             "coverage": "arhivă până la 30.06.2024"},
            {"label": "Transelectrica DAMAS II — Public Reports", "url": SEN_DAMAS_REPORTS_URL,
             "coverage": "date publice de la 01.07.2024"},
        ],
        "method": "o fotografie locală pe zi din endpointul SEN live",
        "limit": ("Comparația este dezactivată până la minimum "
                  f"{min_days} zile; nu este o arhivă oficială completă. "
                  "Consumul zilnic, rezervele contractate și prețurile sunt "
                  "ingerate separat, cu propriul lor sens și interval."),
    }


def _iso_z(value):
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00", "Z")


def _romania_day(day=None):
    """Fereastra zilei civile românești, exprimată exact în UTC."""
    day = day or date.today()
    start = datetime.combine(day, datetime.min.time(), tzinfo=ROMANIA_TZ)
    return start, start + timedelta(days=1)


def _damas_url(endpoint, start, end):
    interval = json.dumps({"from": _iso_z(start), "to": _iso_z(end)},
                          separators=(",", ":"))
    return f"{DAMAS_PUBLIC_REPORT_BASE}/{endpoint}?" + urllib.parse.urlencode(
        {"timeInterval": interval})


def _payload_rows(payload):
    return payload.get("itemList") or [] if isinstance(payload, dict) else []


def _local_delivery_date(interval):
    value = (interval or {}).get("from")
    if not isinstance(value, str):
        return None
    try:
        stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return stamp.astimezone(ROMANIA_TZ).date().isoformat()
    except ValueError:
        return None


def _summary(values, digits=1):
    values = [float(value) for value in values
              if isinstance(value, (int, float))]
    if not values:
        return {"samples": 0, "min": None, "median": None, "max": None}
    return {"samples": len(values), "min": round(min(values), digits),
            "median": round(median(values), digits),
            "max": round(max(values), digits)}


def _damas_interval_minutes(rows, default=15):
    """Pasul real al intervalelor, dedus din `timeInterval`.

    Presupunerea fixă de 15 minute subestima energia de patru ori dacă
    furnizorul livra rânduri orare, iar câmpul o declara tot „15".
    """
    steps = []
    for row in rows:
        interval = row.get("timeInterval") or {}
        try:
            start = datetime.fromisoformat(
                str(interval.get("from")).replace("Z", "+00:00"))
            end = datetime.fromisoformat(
                str(interval.get("to")).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        minutes = round((end - start).total_seconds() / 60)
        if minutes > 0:
            steps.append(minutes)
    if not steps:
        return default
    return max(set(steps), key=steps.count)


def _summarize_damas_consumption(payload, delivery_date):
    rows = sorted(
        (row for row in _payload_rows(payload)
         if _local_delivery_date(row.get("timeInterval")) == delivery_date),
        key=lambda row: (row.get("timeInterval") or {}).get("from") or "")
    forecast = [row.get("grossForecastConsumption") for row in rows]
    realized = [row.get("grossRealizedConsumption") for row in rows]
    forecast_values = [float(value) for value in forecast
                       if isinstance(value, (int, float))]
    realized_values = [float(value) for value in realized
                       if isinstance(value, (int, float))]
    paired = [(float(row["grossForecastConsumption"]),
               float(row["grossRealizedConsumption"]))
              for row in rows
              if isinstance(row.get("grossForecastConsumption"), (int, float))
              and isinstance(row.get("grossRealizedConsumption"), (int, float))]
    latest = next((row for row in reversed(rows)
                   if isinstance(row.get("grossRealizedConsumption"), (int, float))), None)
    expected = len(forecast_values)
    observed = len(realized_values)
    step_minutes = _damas_interval_minutes(rows)
    hours = step_minutes / 60
    return {
        "available": bool(forecast_values or realized_values),
        "delivery_date": delivery_date,
        "interval_minutes": step_minutes,
        "forecast_intervals": expected,
        "realized_intervals": observed,
        "coverage_pct": round(100 * observed / expected, 1) if expected else None,
        "complete": bool(expected and observed == expected),
        "forecast_mw": _summary(forecast_values),
        "realized_mw": _summary(realized_values),
        "forecast_energy_gwh": (round(sum(forecast_values) * hours / 1000, 3)
                                  if forecast_values else None),
        "realized_energy_gwh": (round(sum(realized_values) * hours / 1000, 3)
                                  if realized_values else None),
        "mean_forecast_error_pct": (round(100 * sum(actual - planned
                                             for planned, actual in paired)
                                            / sum(planned for planned, _ in paired), 2)
                                    if paired and sum(planned for planned, _ in paired) else None),
        "latest_realized_interval": ((latest.get("timeInterval") or {}).get("to")
                                     if latest else None),
        "source_url": SEN_DAMAS_REPORTS_URL,
        "kind": "consum brut realizat și prognozat",
        "limit": ("media și energia zilei sunt parțiale până când toate intervalele "
                  "de 15 minute au valori realizate"),
    }


def damas_daily_consumption(day=None):
    day = day or date.today()
    start, end = _romania_day(day)

    def fetch():
        payload = http_json(_damas_url("dailyConsumptionOverview", start, end),
                            timeout=30)
        summary = _summarize_damas_consumption(payload, day.isoformat())
        if not summary["available"]:
            raise RuntimeError("DAMAS nu a returnat consum pentru ziua cerută")
        daily_snapshot("damas_consumption", summary)
        return summary

    return cached(f"damas:consumption:v1:{day.isoformat()}", 10 * 60, fetch)


def _summarize_damas_reserves(payload, delivery_date):
    services = []
    business_states = set()
    for tender in _payload_rows(payload):
        if _local_delivery_date(tender.get("timeInterval")) != delivery_date:
            continue
        if tender.get("businessState"):
            business_states.add(tender["businessState"])
        for service in tender.get("tenderServiceList") or []:
            rows = ((service.get("tenderStatistics") or {})
                    .get("timeIntervalList") or [])
            demand = [row.get("tenderDemand") for row in rows]
            satisfied = [row.get("tenderSatisfiedDemand") for row in rows]
            satisfaction = [float(value) for value in satisfied
                            if isinstance(value, (int, float))]
            if not rows or not satisfaction:
                continue
            # Câmpul vecin `tenderDemand` e în MW. Unitatea lui
            # `tenderSatisfiedDemand` nu e declarată nicăieri în payload: dacă
            # vine tot în MW, tratarea lui ca raport 0–1 dă „35000%" și, mai
            # rău, `all_reported_fully_satisfied=True` — booleanul ar eșua în
            # direcția liniștitoare. Îl normalizăm pe perechi.
            if max(satisfaction) > 1.5:
                pairs = [(float(s), float(d)) for s, d in zip(satisfied, demand)
                         if isinstance(s, (int, float))
                         and isinstance(d, (int, float)) and d]
                if not pairs:
                    continue
                satisfaction = [s / d for s, d in pairs]
            services.append({
                "service": service.get("serviceCode"),
                "intervals": len(satisfaction),
                "demand_mw": _summary(demand),
                "satisfaction_pct": _summary(
                    [100 * value for value in satisfaction]),
                "intervals_below_reported_demand": sum(
                    1 for value in satisfaction if value < 0.9995),
            })
    minimum = min(
        ((row["satisfaction_pct"]["min"], row.get("service"))
         for row in services if row["satisfaction_pct"]["min"] is not None),
        default=(None, None), key=lambda item: item[0] if item[0] is not None else 1e9)
    return {
        "available": bool(services),
        "delivery_date": delivery_date,
        "business_states": sorted(business_states),
        "services": services,
        "minimum_satisfaction_pct": minimum[0],
        "minimum_satisfaction_service": minimum[1],
        "all_reported_intervals_fully_satisfied": bool(services) and all(
            row["intervals_below_reported_demand"] == 0 for row in services),
        "source_url": SEN_DAMAS_REPORTS_URL,
        "kind": "rezultate ale achiziției de capacitate de echilibrare",
        "limit": ("cerere și capacitate contractată, nu rezerva operațională "
                  "disponibilă în timp real; un raport sub 100% nu demonstrează "
                  "singur insuficiența sistemului"),
    }


def damas_reserve_procurement(day=None):
    day = day or date.today()
    start, _ = _romania_day(day)
    # O oră din interiorul zilei selectează numai licitațiile acelei zile și
    # evită descărcarea rezultatelor detaliate pentru zilele vecine.
    query_start = start + timedelta(hours=12)
    query_end = query_start + timedelta(hours=1)

    def fetch():
        payload = http_json(_damas_url("tenderStatistics", query_start, query_end),
                            timeout=45)
        summary = _summarize_damas_reserves(payload, day.isoformat())
        if not summary["available"]:
            raise RuntimeError("DAMAS nu a returnat rezultate de rezervă pentru ziua cerută")
        daily_snapshot("damas_reserves", summary)
        return summary

    return cached(f"damas:reserves:v1:{day.isoformat()}", 30 * 60, fetch)


def _summarize_damas_balancing(system_payload, price_payload, delivery_date):
    system_rows = sorted(
        (row for row in _payload_rows(system_payload)
         if _local_delivery_date(row.get("timeInterval")) == delivery_date),
        key=lambda row: (row.get("timeInterval") or {}).get("from") or "")
    price_rows = sorted(
        (row for row in _payload_rows(price_payload)
         if _local_delivery_date(row.get("timeInterval")) == delivery_date),
        key=lambda row: (row.get("timeInterval") or {}).get("from") or "")
    prices_by_from = {
        (row.get("timeInterval") or {}).get("from"): row for row in price_rows
    }
    usable = [row for row in system_rows
              if isinstance(row.get("estimatedSystemImbalance"), (int, float))]
    latest = usable[-1] if usable else None
    latest_from = ((latest.get("timeInterval") or {}).get("from") if latest else None)
    latest_price = prices_by_from.get(latest_from, {})
    latest_negative_price = latest_price.get("estimatedPriceNegativeImbalance")
    latest_positive_price = latest_price.get("estimatedPricePositiveImbalance")
    negative_prices = [row.get("estimatedPriceNegativeImbalance")
                       for row in price_rows]
    positive_prices = [row.get("estimatedPricePositiveImbalance")
                       for row in price_rows]
    activated = [row.get("activatedReserve") for row in usable]
    imbalance = [abs(row["estimatedSystemImbalance"]) for row in usable]
    return {
        "available": bool(usable),
        "delivery_date": delivery_date,
        "intervals": len(usable),
        "latest_interval": latest.get("timeInterval") if latest else None,
        "latest": ({
            "type": latest.get("type"),
            "estimated_system_imbalance_mw": latest.get("estimatedSystemImbalance"),
            "activated_reserve_mw": latest.get("activatedReserve"),
            "estimated_negative_imbalance_price_lei_mwh": (
                latest_negative_price if isinstance(latest_negative_price, (int, float))
                else None),
            "estimated_positive_imbalance_price_lei_mwh": (
                latest_positive_price if isinstance(latest_positive_price, (int, float))
                else None),
        } if latest else None),
        "max_absolute_imbalance_mw": max(imbalance) if imbalance else None,
        "max_activated_reserve_mw": max(
            (value for value in activated if isinstance(value, (int, float))),
            default=None),
        "estimated_negative_price_lei_mwh": _summary(negative_prices, 2),
        "estimated_positive_price_lei_mwh": _summary(positive_prices, 2),
        "source_url": SEN_DAMAS_REPORTS_URL,
        "kind": "dezechilibru și prețuri estimate; rezervă activată",
        "limit": ("valori operative estimate pe 15 minute, volatile și revizuibile; "
                  "rezerva activată nu arată marja de rezervă rămasă"),
    }


def damas_balancing_context(day=None):
    day = day or date.today()
    start, end = _romania_day(day)

    def fetch():
        system = http_json(_damas_url("estimatedPowerSystemImbalance", start, end),
                           timeout=30)
        prices = http_json(_damas_url("estimatedImbalancePrices", start, end),
                           timeout=30)
        summary = _summarize_damas_balancing(system, prices, day.isoformat())
        if not summary["available"]:
            raise RuntimeError("DAMAS nu a returnat intervale de echilibrare")
        return summary

    return cached(f"damas:balancing:v2:{day.isoformat()}", 5 * 60, fetch)


_RO_MONTHS = {
    "ianuarie": 1, "februarie": 2, "martie": 3, "aprilie": 4,
    "mai": 5, "iunie": 6, "iulie": 7, "august": 8,
    "septembrie": 9, "octombrie": 10, "noiembrie": 11, "decembrie": 12,
}


def _parse_opcom_market_html(html):
    delivery = re.search(
        r"Ziua\s+de\s+livrare.*?(\d{1,2})/(\d{1,2})/(\d{4})\s*\[lei/MWh\]",
        html, re.I | re.S)
    price_row = re.search(
        r"<td[^>]*>\s*ROPEX_DAM\s*\[lei/MWh\]\s*</td>(.*?)</tr>",
        html, re.I | re.S)
    volume_row = re.search(
        r"<td[^>]*>\s*Volum\s*\[MWh\]\s*</td>(.*?)</tr>",
        html, re.I | re.S)
    if not delivery or not price_row:
        raise RuntimeError("pagina OPCOM nu conține rezumatul PZU așteptat")

    def cells(fragment):
        return [_num(_strip_tags(cell).strip()) for cell in
                re.findall(r"<td[^>]*>(.*?)</td>", fragment, re.I | re.S)]

    prices = cells(price_row.group(1))
    volumes = cells(volume_row.group(1)) if volume_row else []
    if len(prices) < 3 or any(value is None for value in prices[:3]):
        raise RuntimeError("valorile Base/Peak/Off-Peak OPCOM nu pot fi parsate")
    dd, mm, yyyy = map(int, delivery.groups())
    delivery_date = date(yyyy, mm, dd).isoformat()

    text = _strip_tags(html)
    monthly = re.search(
        r"Prețul\s+mediu\s+ponderat\s+pe\s+PZU\s+pentru\s+"
        r"([A-Za-zĂÂÎȘŞȚŢăâîșşțţ]+)\s+(\d{4})\s*:\s*([\d.,]+)\s*lei/MWh",
        text, re.I)
    month_reference = None
    if monthly:
        month_name = unicodedata.normalize("NFKD", monthly.group(1)).encode(
            "ascii", "ignore").decode().lower()
        month_number = _RO_MONTHS.get(month_name)
        month_value = _num(monthly.group(3))
        if month_number and month_value is not None:
            month_reference = {
                "month": f"{int(monthly.group(2)):04d}-{month_number:02d}",
                "weighted_average_lei_mwh": month_value,
            }
    comparison = None
    delivery_day = date.fromisoformat(delivery_date)
    previous_month_end = delivery_day.replace(day=1) - timedelta(days=1)
    expected_reference = previous_month_end.strftime("%Y-%m")
    reference_is_previous = bool(
        month_reference and month_reference.get("month") == expected_reference)
    if month_reference:
        month_reference["is_previous_to_delivery"] = reference_is_previous
    if (reference_is_previous and
            month_reference["weighted_average_lei_mwh"]):
        comparison = round(100 * (prices[0] /
                           month_reference["weighted_average_lei_mwh"] - 1), 1)
    return {
        "available": True,
        "delivery_date": delivery_date,
        "base_lei_mwh": prices[0],
        "peak_lei_mwh": prices[1],
        "off_peak_lei_mwh": prices[2],
        "volume_total_mwh": volumes[0] if volumes else None,
        "volume_peak_mwh": volumes[1] if len(volumes) > 1 else None,
        "volume_off_peak_mwh": volumes[2] if len(volumes) > 2 else None,
        "previous_month": month_reference,
        "base_vs_previous_month_pct": comparison,
        "source_url": OPCOM_URL,
        "kind": "rezultat PZU pentru ziua următoare",
        "limit": ("preț angro al pieței pentru ziua următoare; comparația cu "
                  "media lunii precedente are perioade diferite și nu atribuie cauza"),
    }


def opcom_day_ahead():
    def fetch():
        parsed = _parse_opcom_market_html(http_get(OPCOM_URL, timeout=30))
        try:
            delivery = date.fromisoformat(parsed["delivery_date"])
        except (TypeError, ValueError):
            raise RuntimeError("data livrării OPCOM este invalidă")
        if not date.today() <= delivery <= date.today() + timedelta(days=2):
            raise RuntimeError("rezumatul OPCOM nu este pentru ziua următoare")
        daily_snapshot("opcom_pzu", parsed)
        return parsed

    return cached("opcom:pzu:v2", 3 * 3600, fetch)


def sen_market_context():
    """Pachet fail-soft: căderea unei piețe nu ascunde celelalte probe."""
    out = {}
    for key, fetch_fn in (
        ("consumption", damas_daily_consumption),
        ("reserve_procurement", damas_reserve_procurement),
        ("balancing", damas_balancing_context),
        ("day_ahead", opcom_day_ahead),
    ):
        try:
            result = fetch_fn()
            out[key] = {**result["data"], "stale": bool(result.get("stale")),
                        "cache_age_s": result.get("cache_age_s")}
        except Exception as exc:
            out[key] = {"available": False, "error": public_error(exc)}
    out["available_components"] = sum(
        1 for value in out.values()
        if isinstance(value, dict) and value.get("available"))
    out["component_count"] = 4
    return out


# ------------------------- CNE Cernavodă: rapoarte curente oficiale SNN ----
# Pagina IR este lista canonică a rapoartelor curente. Titlurile permit să
# detectăm imediat apariția unui document nou, dar cauza și starea exactă pot
# fi numai în PDF. Pentru documentele revizuite manual păstrăm un rezumat
# structurat și datat; dacă SNN publică un raport Cernavodă necunoscut, NU
# propagăm automat vechiul verdict — îl marcăm pentru revizuire.

SNN_CURRENT_REPORTS_URL = "https://nuclearelectrica.ro/ir/rapoarte-curente/"
SNN_AUDITED_CERNAVODA_REPORTS = {
    "RC-U1-decalare.pdf": {
        "date": "2026-11-11",
        "sha256": "c6eb9f08caf347e812dc0a43c2a8d4c5ce9277dacb1a2dc2d7aa06c91922544c",
        "schedule_only": True,
        "u1": "reconectare programată pentru 13 noiembrie 2026",
        "u2": None,
        "u1_cause": "prelungirea lucrărilor de remediere",
        "water_related": None,
        "note": "Raportul anunță noul program. Realizarea reconectării rămâne neconfirmată.",
    },
    "RC-Status-Update-U2-bvb.pdf": {
        "date": "2026-08-04",
        "sha256": "786f7df06ba8f4dcfeb2b05661b6e98b4ebf1d0149a220e31740983d581de16f",
        "u1": "oprită controlat",
        "u2": "capacitate nominală",
        "u1_cause": "parametri de exploatare legați de nivelul foarte scăzut al Dunării",
        "water_related": True,
        "note": "U2 continuă să funcționeze; U1 rămâne oprită până când nivelul permite reconectarea.",
    },
    "RC-SNN_raport-curent-Unitatea-2-CNE-Cernavoda-ramane-conectata-la-SEN-bvb.pdf": {
        "date": "2026-07-30",
        "sha256": "773e1828b96ab174961cfc0ee2becdee523b17dc845054ab66863a859fb17f9e",
        "u1": "oprită controlat",
        "u2": "conectată la SEN",
        "u1_cause": "parametri de exploatare legați de nivelul foarte scăzut al Dunării",
        "water_related": True,
        "note": "Analiza parametrilor a permis menținerea U2 conectată.",
    },
    "RC-SNN_raport-curent-oprire-u-2-bvb-.pdf": {
        "date": "2026-07-29",
        "sha256": "0d103f141595248ffdb06540b17af0f775ff8b8821e60668acbf25a1699ff68e",
        "u1": "oprită controlat",
        "u2": "oprire controlată anunțată condiționat",
        "u1_cause": "parametri de exploatare legați de nivelul foarte scăzut al Dunării",
        "water_related": True,
        "note": "Raportul anunța o posibilă oprire U2; un raport ulterior poate schimba starea.",
    },
    "RC-SNN_raport-curent-debit-dunare-bvb.pdf": {
        "date": "2026-07-27",
        "sha256": "3a0120e0cf0f290b43838952644e14fead8709fdeeee817ad865d07f2ae69ace",
        "u1": "oprire controlată anunțată",
        "u2": "nespecificată în rezumat",
        "u1_cause": "parametri de exploatare legați de nivelul foarte scăzut al Dunării",
        "water_related": True,
        "note": "Oprirea U1 a fost anunțată pentru 28 iulie 2026.",
    },
    "RC-Reconectare-U1-CNE-Cernavoda.pdf": {
        "date": "2026-07-05",
        "sha256": "4814c18c12663f0d593a6941dbe7ce8b5269d7ecde2b88bb60e9ee86be651b4a",
        "u1": "reconectată la SEN",
        "u2": "nespecificată în rezumat",
        "u1_cause": None,
        "water_related": False,
        "note": "Reconectare după oprirea planificată din 2026; nu este raportul despre episodul de ape mici.",
    },
}


def _parse_snn_cernavoda_reports(page):
    items = []
    for href, label in re.findall(
            r'<a\s+[^>]*href=["\'](https://nuclearelectrica\.ro/[^"\']+\.pdf)["\'][^>]*>(.*?)</a>',
            page, re.S | re.I):
        title = _strip_tags(label).strip()
        normalized = " ".join(_normal_text(title).split())
        if not ("cernavod" in normalized or
                re.search(r"unitat(?:ea|ii)\s*[12]\b", normalized)):
            continue
        if not any(term in normalized for term in (
                "oprir", "oprit", "reconect", "deconect", "ramane conectat",
                "sincroniz", "pornir",
                "functione", "capacitate nominal", "nivel", "debit dun")):
            continue
        filename = urllib.parse.unquote(urllib.parse.urlparse(href).path.rsplit("/", 1)[-1])
        audited = SNN_AUDITED_CERNAVODA_REPORTS.get(filename)
        items.append({
            "title": re.sub(r"\s+", " ", title),
            "url": href,
            "filename": filename,
            "audited": audited is not None,
            **({"audit_date": audited["date"]} if audited else {}),
        })
    return items


def snn_cernavoda_status():
    def fetch():
        page = http_get(SNN_CURRENT_REPORTS_URL, timeout=25, same_host=True)
        reports = _parse_snn_cernavoda_reports(page)
        if not reports:
            raise RuntimeError("nu găsesc rapoarte Cernavodă în lista SNN")

        latest = reports[0]
        audited = SNN_AUDITED_CERNAVODA_REPORTS.get(latest["filename"])
        if not audited:
            return {
                "source_page": SNN_CURRENT_REPORTS_URL,
                "latest_report": latest,
                "needs_review": True,
                "status_available": False,
                "reason": "SNN a publicat un raport Cernavodă nou; conținutul nu a fost încă revizuit.",
                "recent_reports": reports[:6],
            }
        try:
            raw = http_get(latest["url"], timeout=25, binary=True, same_host=True)
            actual_sha256 = hashlib.sha256(raw).hexdigest()
        except Exception:
            return {
                "source_page": SNN_CURRENT_REPORTS_URL,
                "latest_report": latest,
                "needs_review": True,
                "status_available": False,
                "reason": "PDF-ul SNN nu a putut fi reverificat; rezumatul anterior nu este folosit.",
                "recent_reports": reports[:6],
            }
        if actual_sha256 != audited["sha256"]:
            return {
                "source_page": SNN_CURRENT_REPORTS_URL,
                "latest_report": latest,
                "needs_review": True,
                "status_available": False,
                "pdf_sha256": actual_sha256,
                "reason": "Conținutul PDF-ului SNN s-a schimbat la același URL; necesită reverificare.",
                "recent_reports": reports[:6],
            }
        return {
            "source_page": SNN_CURRENT_REPORTS_URL,
            "latest_report": latest,
            "needs_review": False,
            "status_available": not audited.get("schedule_only", False),
            **{key: value for key, value in audited.items() if key != "sha256"},
            "pdf_sha256": actual_sha256,
            "recent_reports": reports[:6],
        }

    result = cached("snn_cernavoda:v3", 30 * 60, fetch)
    data = dict(result["data"])
    if data.get("date"):
        age = (date.today() - date.fromisoformat(data["date"])).days
        data["age_days"] = age if age >= 0 else None
        data["status_fresh"] = (data["status_available"] and not result["stale"]
                                and 0 <= age <= 3)
    return {**result, "data": data}


# ------------------------------------------- DAHITI (altimetrie satelitară) --
# Niveluri măsurate din satelit (TU München) — independent de orice institut
# național. Cont + cheie gratuite: dahiti.dgfi.tum.de → Register → API key.

DAHITI_API = "https://dahiti.dgfi.tum.de/api/v2"


def dahiti_danube():
    key = os.environ.get("DAHITI_KEY", "").strip()
    if not key:
        return {"activ": False,
                "motiv": "Lipsește DAHITI_KEY (cont gratuit pe dahiti.dgfi.tum.de "
                         "→ profil → API key). Cu ea, aplicația arată nivelurile "
                         "măsurate din satelit pe Dunăre, lângă mirele oficiale."}

    def fetch():
        qs = urllib.parse.urlencode({"api_key": key, "basin": "DANUBE"})
        targets = http_json(f"{DAHITI_API}/list-targets/?{qs}")
        if isinstance(targets, dict):
            targets = targets.get("data") or targets.get("targets") or []
        out = []
        for t in targets[:40]:
            entry = {"id": t.get("dahiti_id") or t.get("id"),
                     "nume": t.get("target_name") or t.get("name"),
                     "lat": t.get("latitude"), "lon": t.get("longitude")}
            try:
                q2 = urllib.parse.urlencode({"api_key": key,
                                             "dahiti_id": entry["id"]})
                d = http_json(f"{DAHITI_API}/download-water-level/?{q2}")
                seria = d.get("data") or []
                if seria:
                    last = seria[-1]
                    entry["ultima_data"] = last.get("date") or last.get("datetime")
                    entry["nivel_m"] = last.get("water_level") or last.get("wl")
            except Exception:
                pass
            out.append(entry)
        return {"activ": True, "tinte": out}

    return cached("dahiti", 12 * 3600, fetch)


# ------------------------------------- hydroweb.next (altimetrie satelitară) --
# CNES/Theia: niveluri de apă măsurate din satelit (Sentinel-3/6, SWOT) pe
# stații virtuale. Independent de orice institut național. Cheia API stă în
# data/keys/hydroweb.key sau în env HYDROWEB_KEY. Nivelurile sunt în metri
# față de geoid — alt datum decât mirele, deci se compară variațiile și
# percentilele proprii, nu valorile absolute.

HYDROWEB_STAC = "https://hydroweb.next.theia-land.fr/api/v1/rs-catalog/stac"
HYDROWEB_PUBLIC = "https://hydroweb.next.theia-land.fr/"
HYDROWEB_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126"


def _hydroweb_key():
    k = os.environ.get("HYDROWEB_KEY", "").strip()
    if k:
        return k
    path = os.path.join(BASE_DIR, "data", "keys", "hydroweb.key")
    if os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            return fh.read().strip()
    return ""


def _hydroweb_get(url, key, raw=False, max_bytes=None):
    _validated_https_url(url, {"hydroweb.next.theia-land.fr"})
    _throttle(url)
    req = urllib.request.Request(url, headers={
        "User-Agent": HYDROWEB_UA, "Accept": "application/json,text/plain",
        "X-API-Key": key})
    # Opener propriu: cheia nu pleacă niciodată spre alt host. O schimbare de
    # infrastructură la furnizor trebuie revizuită înainte de a fi permisă.
    opener = urllib.request.build_opener(
        _SameHostRedirect(urllib.parse.urlparse(url).hostname))
    # La indisponibilitatea catalogului rămâne timp pentru livrarea copiei
    # marcate în fereastra de 45 s a interfeței. Activele pot fi mult mai mari.
    with opener.open(req, timeout=40 if raw else 10) as r:
        data = _read_bounded(r, max_bytes if max_bytes is not None else MAX_TEXT_BYTES)
    return data if raw else json.loads(data)


def _parse_hydroweb_txt(text):
    """Seria unei stații virtuale: data, nivel (m), incertitudine (m)."""
    out = []
    for line in text.split("\n"):
        m = re.match(r"(\d{4}-\d{2}-\d{2}) \d{2}:\d{2}\s+(-?\d+\.\d+)\s+(\d+\.\d+)", line)
        if m:
            out.append((m.group(1), float(m.group(2)), float(m.group(3))))
    return out


HYDROWEB_SEARCH_AREAS = (
    ("superior", "8,47,17.5,50.5"),
    ("mijlociu_vest", "16,46.2,20.5,49"),
    ("mijlociu_est", "18,44,23.5,47.5"),
    ("inferior", "21,43,30,46.5"),
)
HYDROWEB_MAINSTEM = {"DANUBE", "DONAU", "DUNAJ", "DUNA", "DUNAV", "DUNAREA"}
HYDROWEB_MAX_AGE_DAYS = 35
HYDROWEB_MAX_UNCERTAINTY_M = 0.25


def _hydroweb_feature_km(feature):
    """Întoarce kilometrul numai pentru Dunărea propriu-zisă, nu afluenți.

    Catalogul folosește numele local al fluviului (Donau, Dunaj, Duna,
    Dunav, Dunărea), deci filtrul vechi `_DUNAREA_` vedea doar cursul inferior.
    """
    sid = (feature.get("id") or "").split("@", 1)[0]
    m = re.match(r"^R_DANUBE_([A-Z0-9-]+)_KM0*(\d+)$", sid.upper())
    if not m or m.group(1) not in HYDROWEB_MAINSTEM:
        return None
    return int(m.group(2))


def _select_hydroweb_features(features, max_statii):
    """Selecție deterministă și spațial stratificată pe întregul fluviu."""
    unique = {}
    for feature in features:
        km = _hydroweb_feature_km(feature)
        assets = feature.get("assets") or {}
        if km is None or not any(k.endswith(".txt") for k in assets):
            continue
        sid = (feature.get("id") or "").split("@", 1)[0]
        unique[sid] = (km, feature)
    candidates = sorted(unique.values(), key=lambda pair: pair[0])
    if len(candidates) <= max_statii:
        return [feature for _, feature in reversed(candidates)]

    low, high = candidates[0][0], candidates[-1][0]
    targets = [low + i * (high - low) / (max_statii - 1)
               for i in range(max_statii)] if max_statii > 1 else [(low + high) / 2]
    remaining = list(candidates)
    selected = []
    for target in targets:
        km, feature = min(remaining, key=lambda pair: (abs(pair[0] - target), pair[0]))
        selected.append((km, feature))
        remaining.remove((km, feature))
    return [feature for _, feature in sorted(selected, key=lambda pair: pair[0], reverse=True)]


def _hydroweb_quality(station, today, stale=False):
    """Reevaluează vârsta la livrare, fără a rescrie istoricul stației."""
    flags = [f for f in station.get("quality_flags", [])
             if f not in ("observatie_veche", "data_invalida", "livrare_expirata")]
    try:
        age = (today - date.fromisoformat(station.get("data"))).days
    except (TypeError, ValueError):
        age = None
    if age is None or age < 0:
        flags.append("data_invalida")
        age = None
    elif age > HYDROWEB_MAX_AGE_DAYS:
        flags.append("observatie_veche")
    if stale:
        flags.append("livrare_expirata")
    return {**station, "vechime_zile": age, "quality_flags": flags,
            "eligibila_detector": station.get("percentila_lunii") is not None and not flags}


def _hydroweb_station_entry(feature, text, fetched_at=None):
    sid = feature["id"].split("@", 1)[0]
    coords = (feature.get("geometry") or {}).get("coordinates") or [None, None]
    km = _hydroweb_feature_km(feature)
    entry = {
        "statie": sid,
        "km": km,
        "segment": "superior" if km is not None and km >= 1900 else
                   "mijlociu" if km is not None and km >= 900 else "inferior",
        "lon": coords[0],
        "lat": coords[1],
        "provider": "CNES/Theia",
        "product_family": "altimetrie_satelitara_hydroweb",
        "feature_id": feature.get("id"),
        # URL-urile activelor HydroWeb sunt semnate și efemere. Nu le
        # serializăm și nu le păstrăm în cache; proveniența publică stabilă este
        # portalul, iar integritatea fișierului este identificată prin SHA-256.
        "source_url": HYDROWEB_PUBLIC,
        "parser_version": "hydroweb-series-v3",
        "raw_sha256": hashlib.sha256(text.encode("utf-8", "replace")).hexdigest(),
        "fetched_at": fetched_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    serie = _parse_hydroweb_txt(text)
    flags = []
    if serie:
        d, v, sig = serie[-1]
        entry.update({"data": d, "observation_time": d, "nivel_m": v,
                      "incertitudine_m": sig, "observatii": len(serie)})
        luna = d[5:7]
        ref = [x[1] for x in serie[:-1] if x[0][5:7] == luna]
        if len(ref) >= 5:
            below = sum(1 for r in ref if r <= v)
            entry["percentila_lunii"] = round(100 * below / len(ref), 1)
            entry["ani_serie"] = len({x[0][:4] for x in serie})
        else:
            flags.append("istoric_lunar_insuficient")
        if len(serie) >= 2:
            entry["variatie_fata_de_precedenta_m"] = round(v - serie[-2][1], 2)
        if sig is None:
            flags.append("incertitudine_lipsa")
        elif sig > HYDROWEB_MAX_UNCERTAINTY_M:
            flags.append("incertitudine_ridicata")
    else:
        flags.append("serie_lipsa")
    entry["quality_flags"] = flags
    return _hydroweb_quality(entry, date.today())


def hydroweb_danube(max_statii=12):
    key = _hydroweb_key()
    if not key:
        return {"activ": False,
                "motiv": "Lipsește cheia hydroweb.next (cont gratuit pe "
                         "hydroweb.next.theia-land.fr → API key în "
                         "data/keys/hydroweb.key sau env HYDROWEB_KEY)."}

    def fetch():
        all_features = []
        for _, bbox in HYDROWEB_SEARCH_AREAS:
            res = _hydroweb_get(
                f"{HYDROWEB_STAC}/search?collections=HYDROWEB_RIVERS_OPE"
                f"&bbox={bbox}&limit=300", key)
            all_features.extend(res.get("features", []))
        feats = _select_hydroweb_features(all_features, max_statii)
        statii = []
        fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for f in feats:
            txt_asset = next((a for k, a in (f.get("assets") or {}).items()
                              if k.endswith(".txt")), None)
            if txt_asset:
                try:
                    text = _hydroweb_get(txt_asset["href"], key, raw=True) \
                        .decode("utf-8", "replace")
                    entry = _hydroweb_station_entry(f, text, fetched_at)
                except Exception as exc:
                    entry = {"statie": f["id"].split("@", 1)[0],
                             "km": _hydroweb_feature_km(f),
                             "eroare": public_error(exc),
                             "quality_flags": ["eroare_citire"],
                             "eligibila_detector": False}
                statii.append(entry)
        if not any(s.get("nivel_m") is not None for s in statii):
            raise RuntimeError("nicio serie HydroWeb cu nivel măsurat")
        eligible = [s for s in statii if s.get("eligibila_detector")]
        payload = {
            "activ": True,
            "statii": statii,
            "statii_eligibile": len(eligible),
            "segmente_eligibile": sorted({s["segment"] for s in eligible}),
            "acoperire_km": [min((s["km"] for s in statii if s.get("km") is not None), default=None),
                             max((s["km"] for s in statii if s.get("km") is not None), default=None)],
            "colectie": "HYDROWEB_RIVERS_OPE (Theia/CNES)",
            "provider": "CNES/Theia",
            "product_family": "altimetrie_satelitara_hydroweb",
            "parser_version": "hydroweb-series-v3",
            "fetched_at": fetched_at,
            "praguri_calitate": {"vechime_max_zile": HYDROWEB_MAX_AGE_DAYS,
                                  "incertitudine_max_m": HYDROWEB_MAX_UNCERTAINTY_M},
            "nota": "selecție stratificată pe cursul principal; niveluri față de "
                    "geoid. Detectorul folosește numai observații proaspete, cu "
                    "incertitudine acceptabilă și istoric lunar suficient",
            "independenta": "independent de mire ca instrument; stațiile apropiate "
                             "și procesările DAHITI ale acelorași misiuni nu sunt voturi distincte",
        }
        daily_snapshot("hydroweb", payload)
        return payload

    result = cached("hydroweb:v4", 12 * 3600, fetch)
    today = date.today()
    stations = [_hydroweb_quality(s, today, result["stale"]) for s in result["data"]["statii"]]
    eligible = [s for s in stations if s["eligibila_detector"]]
    return {**result, "data": {**result["data"], "statii": stations,
                               "statii_eligibile": len(eligible),
                               "segmente_eligibile": sorted({s["segment"] for s in eligible})}}


# ---------------------- OPERA: întinderea apei, radar + optic (NASA/JPL) --
# GIBS publică vizualizările analitice OPERA fără autentificare. Folosim
# aceleași clase discrete din produs (nu clasificăm noi imagini SAR/optice).

OPERA_GIBS_WMS = "https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi"
OPERA_LAYERS = {
    "sentinel1": {
        "layer": "OPERA_L3_Dynamic_Surface_Water_Extent-Sentinel-1",
        "title": "OPERA DSWx-S1",
        "sensor": "Sentinel-1 SAR",
        "product_family": "opera_dswx_sentinel1",
        "lookback_days": 14,
    },
    "hls": {
        "layer": "OPERA_L3_Dynamic_Surface_Water_Extent-HLS",
        "title": "OPERA DSWx-HLS",
        "sensor": "Harmonized Landsat + Sentinel-2",
        "product_family": "opera_dswx_hls",
        "lookback_days": 10,
    },
}
OPERA_ZONES = {
    "portile_fier": {"name": "Porțile de Fier", "bbox": [21.65, 44.1, 23.15, 45.1]},
    "dunarea_de_jos": {"name": "Dunărea de Jos", "bbox": [25.6, 43.5, 28.45, 45.55]},
    "delta": {"name": "Delta Dunării", "bbox": [28.1, 44.65, 29.9, 45.75]},
}


def _paeth(a, b, c):
    p = a + b - c
    pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
    return a if pa <= pb and pa <= pc else b if pb <= pc else c


def _png_rgba_stats(raw):
    """Decodor PNG RGBA minim, stdlib-only, pentru clasele discrete GIBS."""
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("răspunsul nu este PNG")
    pos, width, height, color_type, interlace = 8, None, None, None, None
    chunks = []
    while pos + 12 <= len(raw):
        size = struct.unpack(">I", raw[pos:pos + 4])[0]
        kind = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + size]
        pos += 12 + size
        if kind == b"IHDR":
            width, height, depth, color_type, _, _, interlace = struct.unpack(
                ">IIBBBBB", data)
            if depth != 8 or color_type != 6 or interlace != 0:
                raise ValueError("PNG GIBS cu format neașteptat")
            # Dimensiunile se verifică ÎNAINTE de decomprimare: altfel un IDAT
            # de câteva sute de kiloocteți se poate umfla la sute de megaocteți
            # în memoria firului care servește cererea.
            if width * height > PNG_MAX_PIXELS:
                raise ValueError("PNG peste dimensiunea admisă")
        elif kind == b"IDAT":
            chunks.append(data)
        elif kind == b"IEND":
            break
    if not width or not height or not chunks:
        raise ValueError("PNG incomplet")
    bpp, stride = 4, width * 4
    expected = height * (stride + 1)
    decompressor = zlib.decompressobj()
    decoded = decompressor.decompress(b"".join(chunks), expected + 1)
    if len(decoded) != expected or not decompressor.eof:
        raise ValueError("dimensiune PNG neașteptată")
    previous = bytearray(stride)
    pixels = []
    offset = 0
    for _ in range(height):
        filter_type = decoded[offset]
        offset += 1
        source = decoded[offset:offset + stride]
        offset += stride
        row = bytearray(stride)
        for i, value in enumerate(source):
            left = row[i - bpp] if i >= bpp else 0
            up = previous[i]
            upper_left = previous[i - bpp] if i >= bpp else 0
            if filter_type == 0:
                reconstructed = value
            elif filter_type == 1:
                reconstructed = value + left
            elif filter_type == 2:
                reconstructed = value + up
            elif filter_type == 3:
                reconstructed = value + ((left + up) // 2)
            elif filter_type == 4:
                reconstructed = value + _paeth(left, up, upper_left)
            else:
                raise ValueError("filtru PNG necunoscut")
            row[i] = reconstructed & 0xff
        pixels.extend(tuple(row[i:i + 4]) for i in range(0, stride, 4))
        previous = row

    counts = {"no_data": 0, "not_water": 0, "open_water": 0,
              "inundated_vegetation": 0, "partial_water": 0,
              "masked": 0, "other": 0}
    for r, g, b, a in pixels:
        if a == 0:
            counts["no_data"] += 1
        elif (r, g, b) == (255, 255, 255):
            counts["not_water"] += 1
        elif (r, g, b) == (0, 0, 255):
            counts["open_water"] += 1
        elif (r, g, b) == (0, 255, 0):
            counts["inundated_vegetation"] += 1
        elif (r, g, b) in ((180, 213, 244), (0, 255, 255)):
            counts["partial_water"] += 1
        elif r == g == b:
            counts["masked"] += 1
        else:
            counts["other"] += 1
    total = width * height
    coverage = total - counts["no_data"]
    classified = (counts["not_water"] + counts["open_water"] +
                  counts["inundated_vegetation"] + counts["partial_water"])
    water_like = (counts["open_water"] + counts["inundated_vegetation"] +
                  counts["partial_water"])
    return {
        "width": width, "height": height,
        **counts,
        "coverage_pct": round(100 * coverage / total, 2),
        "classified_pixels": classified,
        "water_like_pixels": water_like,
        "water_like_pct": round(100 * water_like / classified, 2) if classified else None,
    }


def _opera_wms_url(layer, bbox, observation_day, width=512, height=512):
    query = urllib.parse.urlencode({
        "SERVICE": "WMS", "REQUEST": "GetMap", "VERSION": "1.1.1",
        "LAYERS": layer, "STYLES": "", "SRS": "EPSG:4326",
        "BBOX": ",".join(str(v) for v in bbox), "WIDTH": width,
        "HEIGHT": height, "FORMAT": "image/png", "TRANSPARENT": "true",
        "TIME": observation_day,
    }, safe=",/")
    return f"{OPERA_GIBS_WMS}?{query}"


def _opera_latest_observation(kind, zone_id, zone):
    spec = OPERA_LAYERS[kind]
    for delta in range(spec["lookback_days"] + 1):
        observation_day = (date.today() - timedelta(days=delta)).isoformat()
        url = _opera_wms_url(spec["layer"], zone["bbox"], observation_day)
        raw = http_get(url, timeout=45, binary=True)
        try:
            stats = _png_rgba_stats(raw)
        except ValueError:
            continue
        # O fâșie minusculă poate fi doar marginea unei scene. Nu o prezentăm
        # ca observație a întregii zone de control.
        if stats["coverage_pct"] < 5 or stats["classified_pixels"] < 100:
            continue
        flags = []
        if stats["coverage_pct"] < 25:
            flags.append("acoperire_partiala")
        if stats["masked"] > stats["classified_pixels"]:
            flags.append("mascare_extinsa")
        return {
            "zone_id": zone_id, "zone": zone["name"], "bbox": zone["bbox"],
            "data": observation_day, "observation_time": observation_day,
            "vechime_zile": delta, "provider": "NASA/JPL via GIBS",
            "product": spec["title"], "sensor": spec["sensor"],
            "product_family": spec["product_family"],
            "quality_flags": flags, "stats": stats,
            "parser_version": "opera-gibs-rgba-v1",
            "raw_sha256": hashlib.sha256(raw).hexdigest(),
            "source_url": url,
            "png_base64": base64.b64encode(raw).decode("ascii"),
        }
    return {"zone_id": zone_id, "zone": zone["name"], "bbox": zone["bbox"],
            "product": spec["title"], "sensor": spec["sensor"],
            "product_family": spec["product_family"],
            "quality_flags": ["fara_acoperire_recenta"], "data": None}


def _without_images(value):
    if isinstance(value, dict):
        return {k: _without_images(v) for k, v in value.items() if k != "png_base64"}
    if isinstance(value, list):
        return [_without_images(v) for v in value]
    return value


def opera_surface_water():
    def fetch():
        zones = {}
        for zone_id, zone in OPERA_ZONES.items():
            zones[zone_id] = {
                "name": zone["name"], "bbox": zone["bbox"],
                "sentinel1": _opera_latest_observation("sentinel1", zone_id, zone),
                "hls": _opera_latest_observation("hls", zone_id, zone),
            }
        payload = {
            "activ": True, "mode": "shadow", "zones": zones,
            "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "access": "public, fără cont, prin NASA GIBS",
            "independenta": "radar și optic sunt senzori diferiți, dar ambele "
                             "hărți folosesc familia de algoritmi OPERA DSWx",
            "nota": "suprafața apei este context datat; nu intră în verdict "
                    "până când arhiva locală permite un baseline sezonier",
        }
        daily_snapshot("opera", _without_images(payload))
        return payload
    return cached("opera:gibs:v2", 12 * 3600, fetch)


def opera_surface_status():
    result = opera_surface_water()
    return {**result, "data": _without_images(result["data"])}


def opera_surface_map(kind, zone_id):
    if kind not in OPERA_LAYERS or zone_id not in OPERA_ZONES:
        raise KeyError("strat sau zonă OPERA necunoscută")
    result = opera_surface_water()
    observation = result["data"]["zones"][zone_id][kind]
    encoded = observation.get("png_base64")
    if not encoded:
        raise RuntimeError("OPERA nu are imagine recentă pentru această zonă")
    return base64.b64decode(encoded)


# ---------------- Copernicus Data Space: zăpadă și umiditatea solului ------

CDSE_STAC = "https://stac.dataspace.copernicus.eu/v1"
CDSE_SFEOS = "https://stac.opensearch.dataspace.copernicus.eu/v1"
CDSE_CUTOVER = date(2027, 1, 12)
CDSE_BASIN_BBOX = [8, 42, 30, 50]
CDSE_CONTEXT = {
    "snow": {
        "collection": "clms_sce_europe_500m_daily_v1_cog",
        "title": "Snow Cover Extent Europe 500 m",
        "product_family": "clms_snow_extent_modis_viirs",
        "lookback_days": 30,
        "role": "indicator fizic amonte; context, nu debit măsurat",
    },
    "soil": {
        "collection": "clms_ssm_europe_1km_daily_v1_cog",
        "title": "Surface Soil Moisture Europe 1 km",
        "product_family": "clms_soil_moisture_sentinel1",
        "lookback_days": 45,
        "role": "starea antecedentă a solului; context, nu adevăr hidrologic",
        "quality_notice": "https://land.copernicus.eu/en/production-updates/"
                          "radio-frequency-interference-affecting-surface-soil-moisture-products",
    },
}


def _cdse_thumbnail(url, product):
    _validated_https_url(url, {"thumbnails.dataspace.copernicus.eu"})
    parts = urllib.parse.urlsplit(url)
    allowed = {"SERVICE", "VERSION", "REQUEST", "LAYERS", "CRS", "BBOX",
               "WIDTH", "HEIGHT", "FORMAT", "TRANSPARENT"}
    query = urllib.parse.parse_qs(parts.query, keep_blank_values=True)
    layers = query.get("LAYERS", [])
    if (parts.netloc != "thumbnails.dataspace.copernicus.eu" or parts.path != "/wms"
            or parts.fragment or not query.keys() <= allowed or len(layers) != 1
            or not re.fullmatch(r"[a-zA-Z0-9_.-]{1,200}", product)
            or f"/{product}/" not in layers[0]):
        raise RuntimeError("vizualizare CDSE necunoscută")
    return url


def _cdse_latest_feature(kind, spec, deadline=None):
    today = date.today()
    start = today - timedelta(days=spec["lookback_days"])
    query = urllib.parse.urlencode({
        "bbox": ",".join(str(v) for v in CDSE_BASIN_BBOX),
        "datetime": f"{start}T00:00:00Z/{today}T23:59:59Z",
        "limit": 20,
    }, safe=",/:")
    # Migrarea SFEOS din 12 ianuarie. Nu urmărim redirectări între gazde.
    catalogs = (CDSE_SFEOS, CDSE_STAC) if today < CDSE_CUTOVER else (CDSE_STAC, CDSE_SFEOS)
    failures = []
    for catalog in catalogs:
        timeout = min(8, deadline - time.monotonic()) if deadline is not None else 8
        if timeout <= 0:
            raise TimeoutError("bugetul de timp CDSE a expirat")
        try:
            response = http_json(
                f"{catalog}/collections/{spec['collection']}/items?{query}",
                timeout=timeout, same_host=True)
            if (response.get("type") != "FeatureCollection" or
                    not isinstance(response.get("features"), list)):
                raise ValueError("format STAC necunoscut")
            if not response["features"]:
                continue
            candidates = []
            for item in response["features"]:
                if (item.get("collection") != spec["collection"] or item.get("type") != "Feature"
                        or not isinstance(item.get("id"), str) or not item["id"]):
                    continue
                stamp = item["properties"]["datetime"]
                instant = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
                if instant.tzinfo is None:
                    continue
                day = instant.astimezone(timezone.utc).date()
                if start <= day <= today:
                    candidates.append((instant, day, item))
            _, day, feature = max(candidates, key=lambda row: row[0])
            thumbnail = _cdse_thumbnail(feature["assets"]["thumbnail"]["href"], feature["id"])
        except (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError) as exc:
            failures.append(exc)
            continue
        return {
            "activ": True, "id": feature["id"], "data": day.isoformat(),
            "observation_time": feature["properties"]["datetime"],
            "vechime_zile": (today - day).days,
            "catalog": catalog, "collection": spec["collection"], "title": spec["title"],
            "product_family": spec["product_family"], "role": spec["role"],
            "thumbnail_url": thumbnail, "quality_notice": spec.get("quality_notice"),
            "provider": "Copernicus Land Monitoring Service / CDSE",
            "parser_version": "cdse-stac-v2",
            "access": "catalog și vizualizare publice; descărcare completă cu cont CDSE gratuit",
        }
    if failures:
        raise failures[-1]
    return {"activ": False, "collection": spec["collection"], "title": spec["title"],
            "motiv": "nicio observație recentă în catalog"}


def copernicus_land_context():
    # Un eșec temporar pe un strat nu devine o „reușită” de șase ore
    # împreună cu celălalt. Fiecare are propriul single-flight și backoff.
    layers = {}
    deadline = time.monotonic() + 32
    for kind, spec in CDSE_CONTEXT.items():
        def fetch(kind=kind, spec=spec):
            layer = _cdse_latest_feature(kind, spec, deadline)
            return {**layer, "fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}

        unavailable = {"activ": False, "collection": spec["collection"], "title": spec["title"]}
        try:
            result = cached(f"cdse:land-layer:v1:{kind}", 6 * 3600, fetch)
        except Exception as exc:
            layers[kind] = {**unavailable, "motiv": public_error(exc), "eroare": True}
            continue

        layer = {**result["data"], "stale": result["stale"], "cache_age_s": result.get("cache_age_s")}
        if result["stale"]:
            layer = {**unavailable, "motiv": "catalog din cache expirat", "stale": True,
                     "cache_age_s": result.get("cache_age_s"), "fetched_at": layer.get("fetched_at")}
        elif layer["activ"]:
            age = (date.today() - date.fromisoformat(layer["data"])).days
            if not 0 <= age <= spec["lookback_days"]:
                layer = {**unavailable, "motiv": "observație expirată",
                         "cache_age_s": result.get("cache_age_s"), "fetched_at": layer.get("fetched_at")}
            else:
                layer["vechime_zile"] = age
        layers[kind] = layer

    active = any(v["activ"] for v in layers.values())
    stale = not active and any(v.get("stale") for v in layers.values())
    if not active and not stale and any(v.get("eroare") for v in layers.values()):
        raise RuntimeError("catalogul Copernicus Land nu a putut fi verificat")
    payload = {
        "activ": active, "bbox": CDSE_BASIN_BBOX, "straturi": layers,
        "fetched_at": min((v["fetched_at"] for v in layers.values() if v.get("fetched_at")), default=None),
        "nota": "straturi satelitare de context; quality notice și data "
                "observației rămân atașate fiecărei imagini",
    }
    ages = [v["cache_age_s"] for v in layers.values() if v.get("cache_age_s") is not None]
    return {"data": payload, "stale": stale, "cache_age_s": max(ages, default=None)}


class ProductChanged(ValueError):
    """ID-ul cerut nu corespunde produsului din catalogul curent."""


def copernicus_land_map(kind, product=None):
    if kind not in CDSE_CONTEXT:
        raise KeyError("strat Copernicus necunoscut")
    layer = copernicus_land_context()["data"]["straturi"][kind]
    if not layer.get("activ") or not layer.get("thumbnail_url"):
        raise RuntimeError("stratul Copernicus nu are vizualizare recentă")
    if product is not None and product != layer["id"]:
        raise ProductChanged("produsul Copernicus s-a schimbat, recitiți catalogul")
    # URL-ul oficial păstrează imaginea europeană și BBOX-ul din catalog.
    url = _cdse_thumbnail(layer["thumbnail_url"], layer["id"])

    def fetch():
        raw = http_get(url, timeout=30, binary=True, same_host=True)
        if not raw.startswith(b"\x89PNG\r\n\x1a\n") or len(raw) < 500:
            raise RuntimeError("Copernicus nu a returnat o hartă PNG validă")
        return {"png_base64": base64.b64encode(raw).decode("ascii"),
                "data": layer.get("data"), "raw_sha256": hashlib.sha256(raw).hexdigest()}
    identity = hashlib.sha256((layer["id"] + "\n" + url).encode()).hexdigest()
    result = cached(f"cdse:land-map:v2:{kind}:{identity}", 12 * 3600, fetch, stale_ok=False)
    return base64.b64decode(result["data"]["png_base64"])


# --------------- NASA Earthdata CMR: catalogul misiunilor complementare ---

CMR_GRANULES = "https://cmr.earthdata.nasa.gov/search/granules.json"
CMR_SOURCES = {
    "swot": {
        "short_name": "SWOT_L2_HR_RiverSP_reach_D", "title": "SWOT RiverSP Version D",
        "signal": "nivel, pantă, lățime, suprafață și debit derivat pe reach",
        "product_family": "swot_karin_riversp", "lookback_days": 120,
    },
    "smap": {
        "short_name": "SPL3SMP_E", "title": "SMAP Enhanced L3 9 km",
        "signal": "umiditatea zilnică a solului, arhivă din 2015",
        "product_family": "smap_lband_soil_moisture", "lookback_days": 30,
    },
    "icesat2": {
        "short_name": "ATL13", "title": "ICESat-2 ATL13",
        "signal": "nivel al apei măsurat cu laser, control punctual",
        "product_family": "icesat2_atlas_altimetry", "lookback_days": 730,
    },
    "nisar": {
        "short_name": "NISAR_L3_SME2_PROVISIONAL_V1", "title": "NISAR SME2 provisional",
        "signal": "umiditatea solului la scară de câmp; produs nou, shadow only",
        "product_family": "nisar_lband_soil_moisture", "lookback_days": 120,
    },
}


def _earthdata_token_present():
    if os.environ.get("EARTHDATA_TOKEN"):
        return True
    return os.path.isfile(os.path.join(BASE_DIR, "data", "keys", "earthdata.token"))


def _cmr_source_status(source_id, spec):
    start = (date.today() - timedelta(days=spec["lookback_days"])).isoformat()
    query = urllib.parse.urlencode({
        "short_name": spec["short_name"],
        "bounding_box": ",".join(str(v) for v in CDSE_BASIN_BBOX),
        "temporal": f"{start}T00:00:00Z,{date.today().isoformat()}T23:59:59Z",
        "page_size": 3, "sort_key": "-start_date",
    }, safe=",/:" )
    response = http_json(f"{CMR_GRANULES}?{query}", timeout=45)
    entries = (response.get("feed") or {}).get("entry") or []
    if not entries:
        return {"activ": False, "catalog_activ": True,
                "motiv": f"fără granule în ultimele {spec['lookback_days']} zile"}
    latest = max(entries, key=lambda e: e.get("time_start") or "")
    observed = latest.get("time_start")
    observed_day = observed[:10] if observed else None
    age = (date.today() - date.fromisoformat(observed_day)).days if observed_day else None
    return {
        "activ": True, "catalog_activ": True, "id": source_id,
        "title": spec["title"], "short_name": spec["short_name"],
        "signal": spec["signal"], "product_family": spec["product_family"],
        "ultima_granula": latest.get("producer_granule_id") or latest.get("title"),
        "observation_time": observed, "data": observed_day, "vechime_zile": age,
        "download_configurat": _earthdata_token_present(),
        "access": "metadate publice; fișiere cu Earthdata Login gratuit",
        "mode": "catalog_only",
        "parser_version": "cmr-granules-v1",
    }


def earthdata_satellite_catalog():
    def fetch():
        sources = {}
        for source_id, spec in CMR_SOURCES.items():
            try:
                sources[source_id] = _cmr_source_status(source_id, spec)
            except Exception as exc:
                sources[source_id] = {"activ": False, "catalog_activ": False,
                                      "title": spec["title"], "motiv": public_error(exc)}
        if not any(s.get("catalog_activ") for s in sources.values()):
            raise RuntimeError("catalogul NASA CMR nu a răspuns pentru nicio misiune")
        return {
            "activ": any(s.get("catalog_activ") for s in sources.values()),
            "sources": sources,
            "download_configurat": _earthdata_token_present(),
            "nota": "catalogul confirmă existența și prospețimea granulelor; "
                    "nu pretinde că valorile protejate au fost încă ingerate",
        }
    return cached("earthdata:catalog:v3", 6 * 3600, fetch)


# ---------------- registru de proveniență și dependență între toate sursele -

EVIDENCE_SOURCES = {
    "pegelonline": {"provider": "WSV / VIA DONAU", "kind": "masurat",
                    "family": "gauge_de_at", "mode": "active"},
    "inhga": {"provider": "INHGA", "kind": "masurat",
              "family": "gauge_ro_inhga", "mode": "active"},
    "inhga_tributaries": {"provider": "INHGA", "kind": "prognoza_oficiala",
                           "family": "inhga_monthly_basin_forecast",
                           "mode": "active_context"},
    "anar_resources": {"provider": "Administrația Națională Apele Române",
                         "kind": "comunicat_oficial_structurat",
                         "family": "anar_national_water_resources",
                         "mode": "active_context",
                         "url": ANAR_MANAGEMENT_URL},
    "afdj": {"provider": "AFDJ", "kind": "masurat",
             "family": "gauge_ro_afdj", "mode": "active"},
    "rhmz": {"provider": "RHMZ Serbia", "kind": "masurat",
             "family": "gauge_rs_rhmz", "mode": "active"},
    "hydroinfo": {"provider": "OVF Hungary", "kind": "masurat",
                  "family": "gauge_hu_ovf", "mode": "active"},
    "danubehis": {"provider": "ICPDR, valori OVF", "kind": "masurat_retransmis",
                  "family": "gauge_hu_ovf", "mode": "active"},
    "danubehis_ro_tributaries": {
        "provider": "NIHWM/INHGA via ICPDR DanubeHIS",
        "kind": "masurat_brut_retransmis",
        "family": "gauge_ro_nihwm",
        "mode": "active_context",
    },
    "danubestream": {"provider": "FAIRway / administrații naționale", "kind": "masurat_agregat",
                     "family": "navigation_gauge_aggregation", "mode": "active"},
    "glofas": {"provider": "Copernicus CEMS / Open-Meteo delivery", "kind": "model",
               "family": "lisflood_glofas", "mode": "active"},
    "glofas_ro_tributaries": {
        "provider": "Copernicus CEMS / Open-Meteo delivery",
        "kind": "model_climatologie_sectiuni",
        "family": "lisflood_glofas",
        "mode": "active_context",
    },
    "era5": {"provider": "Copernicus C3S / Open-Meteo delivery", "kind": "reanaliza",
             "family": "era5_reanalysis", "mode": "active"},
    "edo": {"provider": "Copernicus EDO", "kind": "model_compozit",
            "family": "copernicus_drought_lisflood", "mode": "context"},
    "hydroweb": {"provider": "CNES/Theia", "kind": "masurat_orbita",
                 "family": "radar_altimetry_missions", "mode": "active_shadow"},
    "dahiti": {"provider": "DGFI-TUM", "kind": "masurat_orbita_procesare_alternativa",
               "family": "radar_altimetry_missions", "mode": "optional_free_key"},
    "opera_s1": {"provider": "NASA/JPL OPERA", "kind": "clasificare_satelit",
                 "family": "sentinel1_scene_opera", "mode": "active_shadow"},
    "opera_hls": {"provider": "NASA/JPL OPERA", "kind": "clasificare_satelit",
                  "family": "hls_scene_opera", "mode": "active_shadow"},
    "clms_snow": {"provider": "Copernicus Land / CDSE", "kind": "observatie_satelit",
                  "family": "modis_viirs_snow", "mode": "active_context"},
    "clms_soil": {"provider": "Copernicus Land / CDSE", "kind": "observatie_satelit",
                  "family": "sentinel1_soil_moisture", "mode": "active_context"},
    "grace": {"provider": "GRACE/GRACE-FO, SAGSA/Theia", "kind": "masurat_orbita",
              "family": "grace_gravimetry", "mode": "active_lagged"},
    "sen": {"provider": "Transelectrica", "kind": "masurat_sistem_energetic",
             "family": "transelectrica_sen", "mode": "active",
             "url": SEN_URL},
    "sen_history_local": {"provider": "Transelectrica", "kind": "istoric_auto_acumulat",
                           "family": "transelectrica_sen", "mode": "accumulating",
                           "url": SEN_DAMAS_REPORTS_URL},
    "sen_damas_market": {
        "provider": "Transelectrica DAMAS II",
        "kind": "consum_rezerve_contractate_echilibrare",
        "family": "transelectrica_market_operation",
        "mode": "active",
        "url": SEN_DAMAS_REPORTS_URL,
    },
    "opcom_pzu": {"provider": "OPCOM", "kind": "pret_piata_ziua_urmatoare",
                   "family": "opcom_day_ahead_market", "mode": "active_context",
                   "url": OPCOM_URL},
    "swot_direct": {"provider": "NASA/JPL PO.DAAC", "kind": "produs_satelit",
                    "family": "swot_karin_riversp", "mode": "catalog_only_free_account"},
    "smap": {"provider": "NASA NSIDC", "kind": "produs_satelit",
             "family": "smap_lband_soil", "mode": "catalog_only_free_account"},
    "icesat2": {"provider": "NASA NSIDC", "kind": "masurat_laser",
                "family": "icesat2_atlas", "mode": "catalog_only_free_account"},
    "nisar": {"provider": "NASA/ISRO ASF", "kind": "produs_satelit_provisional",
              "family": "nisar_lband_soil", "mode": "catalog_only_free_account"},
    "jrc_global_surface_water": {"provider": "EC JRC", "kind": "baseline_satelit",
                                 "family": "landsat_surface_water_history",
                                 "mode": "documented_baseline",
                                 "url": "https://global-surface-water.appspot.com/download"},
    "clms_fsc_sws": {"provider": "Copernicus Land", "kind": "zapada_high_resolution",
                     "family": "sentinel1_sentinel2_snow", "mode": "documented_free_account",
                     "url": "https://land.copernicus.eu/en/products/snow"},
    "grdc": {"provider": "Global Runoff Data Centre / WMO", "kind": "masurat_istoric",
             "family": "grdc_in_situ_discharge", "mode": "optional_noncommercial_request",
             "url": "https://portal.grdc.bafg.de",
             "terms": "date brute numai pentru cercetare; fără redistribuire"},
    "grdc_wmo_2024": {"provider": "GRDC / WMO via Zenodo", "kind": "masurat_istoric",
                      "family": "grdc_in_situ_discharge", "mode": "documented_cc_by_nc_snapshot",
                      "url": "https://doi.org/10.5281/zenodo.19126732",
                      "coverage": "1991-2024; fără stație pe cursul principal al Dunării în ediția verificată"},
}

EVIDENCE_DEPENDENCIES = [
    {"members": ["inhga", "inhga_tributaries", "danubehis_ro_tributaries"],
     "relationship": "același furnizor național NIHWM/INHGA; produse și căi diferite, nu confirmări instituționale independente",
     "count_as": 1},
    {"members": ["sen", "sen_history_local", "sen_damas_market"],
     "relationship": "aceeași instituție Transelectrica; fluxuri operaționale diferite, dar nu confirmări instituționale independente",
     "count_as": 1},
    {"members": ["hydroinfo", "danubehis"],
     "relationship": "aceleași măsurători OVF, două căi de livrare",
     "count_as": 1},
    {"members": ["afdj", "danubestream"],
     "relationship": "posibilă retransmitere a aceleiași mire naționale; cross-check de livrare, nu independență garantată",
     "count_as": 1},
    {"members": ["hydroweb", "dahiti"],
     "relationship": "procesări diferite pot folosi aceleași misiuni de altimetrie",
     "count_as": 1},
    {"members": ["hydroweb", "swot_direct"],
     "relationship": "HydroWeb poate include SWOT; granula directă aduce flags/proveniență, nu un senzor nou",
     "count_as": 1},
    {"members": ["opera_s1", "clms_soil"],
     "relationship": "produse diferite care pot porni din aceeași scenă Sentinel-1",
     "count_as": 1},
    {"members": ["glofas", "edo"],
     "relationship": "produse Copernicus/LISFLOOD corelate; nu sunt două modele complet independente",
     "count_as": 1},
    {"members": ["grace"],
     "relationship": "un al doilea procesor GRACE validează procesarea, nu adaugă o misiune independentă",
     "count_as": 1},
    {"members": ["grdc", "grdc_wmo_2024"],
     "relationship": "același furnizor și aceleași observații in-situ pot apărea în produse cu licențe și intervale diferite",
     "count_as": 1},
]


def evidence_source_registry():
    modes = {}
    for source in EVIDENCE_SOURCES.values():
        modes[source["mode"]] = modes.get(source["mode"], 0) + 1
    return {
        "sources": EVIDENCE_SOURCES,
        "dependencies": EVIDENCE_DEPENDENCIES,
        "summary": {"sources": len(EVIDENCE_SOURCES), "by_mode": modes},
        "rule": "membrii aceleiași dependențe nu se însumează ca voturi independente",
    }


# ---------------------------- gravimetrie GRACE (apa totală din bazin) -------
# Produs SAGSA/Theia din misiunile GRACE/GRACE-FO: anomalia lunară a apei
# totale (suprafață + sol + subteran), grilă 1°, în km³/celulă. Decalaj de
# publicare ~1 an — util ca tendință a rezervei, nu ca „azi". Necesită h5py.

GRAV_BOX = {"lat_min": 43.0, "lat_max": 49.5, "lon_min": 8.0, "lon_max": 30.0}

# segmente de bazin — granularitatea maximă onestă la rezoluția GRACE (~300 km);
# semnalul „curge" între casete vecine, deci valorile pe segment sunt orientative
GRAV_SEGMENTS = {
    "superior": {"name": "superior (DE/AT, Alpi)",           "lat_min": 46.0, "lat_max": 50.0, "lon_min": 8.0,  "lon_max": 17.0},
    "mijlociu": {"name": "mijlociu (SK/HU, Sava/Drava/Tisa)", "lat_min": 44.0, "lat_max": 49.5, "lon_min": 17.0, "lon_max": 23.0},
    "inferior": {"name": "inferior (RO/BG/MD)",              "lat_min": 43.0, "lat_max": 48.5, "lon_min": 23.0, "lon_max": 30.0},
}


def _grav_month_values(nc_bytes):
    """Suma anomaliei (km³) pe caseta totală + pe cele trei segmente."""
    import h5py
    import tempfile
    boxes = {"total": GRAV_BOX, **GRAV_SEGMENTS}
    sums = {k: 0.0 for k in boxes}
    with tempfile.NamedTemporaryFile(suffix=".nc", delete=True) as tmp:
        tmp.write(nc_bytes)
        tmp.flush()
        with h5py.File(tmp.name, "r") as f:
            lat = f["latitude"][:]
            lon = f["longitude"][:]
            tw = f["total_water"][0]
            mask = f["land_mask"][:]
            for i, la in enumerate(lat):
                if not (42.5 <= la <= 50.5):
                    continue
                for j, lo in enumerate(lon):
                    if not (7.5 <= lo <= 30.5):
                        continue
                    v = tw[i, j]
                    if mask[i, j] != 1 or v != v:
                        continue
                    for k, b in boxes.items():
                        if (b["lat_min"] <= la <= b["lat_max"]
                                and b["lon_min"] <= lo <= b["lon_max"]):
                            sums[k] += float(v)
    return {k: round(s, 2) for k, s in sums.items()}


def hydroweb_gravimetry(luni=290):
    key = _hydroweb_key()
    if not key:
        return {"activ": False, "motiv": "lipsește cheia hydroweb.next"}
    try:
        import h5py  # noqa: F401
    except ImportError:
        return {"activ": False,
                "motiv": "necesită parserul HDF5: pip3 install h5py"}

    def fetch():
        res = _hydroweb_get(
            f"{HYDROWEB_STAC}/search?collections=GRAVIMETRY_TOTAL_WATER"
            f"&sortby=-properties.datetime&limit={luni}", key)
        serie = []
        for f in res.get("features", []):
            m = re.search(r"_(\d{4}-\d{2})@", f.get("id", ""))
            if not m:
                continue
            luna = m.group(1)
            hit = cache_get(f"grav2:{luna}", max_age=10 ** 9)
            if hit:
                serie.append({"luna": luna, **hit["data"]})
                continue
            nc = next((a for k, a in (f.get("assets") or {}).items()
                       if k.endswith(".nc")), None)
            if not nc:
                continue
            try:
                vals = _grav_month_values(_hydroweb_get(
                    nc["href"], key, raw=True, max_bytes=MAX_DATASET_BYTES))
                cache_put(f"grav2:{luna}", vals, 10 ** 9)
                serie.append({"luna": luna, **vals})
            except Exception:
                continue
        if not serie:
            raise RuntimeError("nicio lună de gravimetrie descărcabilă")
        serie.sort(key=lambda x: x["luna"])
        ultima = serie[-1]

        def rank(camp):
            ref = [s[camp] for s in serie[:-1]
                   if s["luna"][5:] == ultima["luna"][5:] and camp in s]
            return {"anomalie_km3": ultima.get(camp),
                    "mai_seci": sum(1 for v in ref if v < ultima.get(camp, 0)),
                    "ani": len(ref)}

        segmente = {k: {**rank(k), "nume": v["name"]}
                    for k, v in GRAV_SEGMENTS.items()}
        return {"activ": True, "serie": serie,
                "ultima": {"luna": ultima["luna"],
                           "anomalie_km3": ultima.get("total")},
                "ani_mai_seci_aceeasi_luna": rank("total")["mai_seci"],
                "ani_comparati": rank("total")["ani"],
                "segmente": segmente,
                "caseta": GRAV_BOX,
                "nota": "anomalia apei totale (suprafață+sol+subteran) în km³; "
                        "segmentele sunt orientative — rezoluția reală GRACE e "
                        "~300 km, semnalul se amestecă între casete vecine; "
                        "decalaj de publicare ~1 an"}

    return cached("gravimetrie", 7 * 86400, fetch)


# ------------------------------------------------ GRDC (istoric măsurat) --
# Global Runoff Data Centre (Koblenz): serii MĂSURATE multidecenale. Pentru
# comparația de la intrarea în deltă selectăm explicit Ceatal Izmail (6742900),
# nu primul fișier alfabetic dintr-un pachet cu mai multe stații. Datele clasice
# se cer gratuit, numai pentru uz necomercial, pe portal.grdc.bafg.de; fișierul
# *_Q_Day.Cmd.txt primit se pune în data/grdc/ și rămâne local.

GRDC_DIR = os.path.join(BASE_DIR, "data", "grdc")
GRDC_CEATAL_ID = "6742900"


def _grdc_parse_file(path):
    """Parsează exportul zilnic GRDC ASCII fără a pierde metadatele/proveniența."""
    series = {}
    metadata = {}
    digest = hashlib.sha256()
    with open(path, "rb") as raw:
        payload = raw.read()
    digest.update(payload)
    text = payload.decode("utf-8", errors="replace")
    for line in text.splitlines():
        if line.startswith("#"):
            if ":" in line:
                key, value = line.lstrip("# ").split(":", 1)
                metadata[key.strip().lower()] = value.strip()
            continue
        m = re.match(r"(\d{4}-\d{2}-\d{2});[^;]*;\s*(-?\d+(?:\.\d+)?)", line)
        if m and float(m.group(2)) > -900:
            series[m.group(1)] = float(m.group(2))
    station_id = metadata.get("grdc-no.", "")
    return {
        "path": path,
        "fisier": os.path.basename(path),
        "station_id": station_id,
        "statie": metadata.get("station", os.path.basename(path)),
        "rau": metadata.get("river"),
        "tara": metadata.get("country"),
        "interval_declarat": metadata.get("time series"),
        "ultima_actualizare": metadata.get("last update"),
        "raw_sha256": digest.hexdigest(),
        "_serie": series,
    }


def grdc_series(station_id=GRDC_CEATAL_ID):
    """Rezultatul e cache-uit: altfel fiecare cerere reparsa toate fișierele.

    Azi directorul e gol, deci costul e zero — dar exportul GRDC pe care
    DEPLOY.md îi cere operatorului să-l urce are zeci de ani de valori zilnice,
    iar /api/grdc e public.
    """
    return cached(f"grdc:v1:{station_id}", 24 * 3600,
                  lambda: _grdc_series_uncached(station_id))["data"]


def _grdc_series_uncached(station_id):
    if not os.path.isdir(GRDC_DIR):
        return {"activ": False, "motiv": "director data/grdc/ inexistent"}
    files = [f for f in sorted(os.listdir(GRDC_DIR))
             if f.lower().endswith((".txt", ".csv", ".day"))]
    if not files:
        return {"activ": False,
                "motiv": "Niciun export zilnic GRDC în data/grdc/. Cere seria "
                         "Ceatal Izmail (GRDC 6742900) în format GRDC ASCII și "
                         "păstrează fișierul primit local."}

    parsed = [_grdc_parse_file(os.path.join(GRDC_DIR, f)) for f in files]
    selected = next((item for item in parsed if item["station_id"] == station_id), None)
    if selected is None:
        selected = next((item for item in parsed
                         if station_id in item["fisier"]), None)
    if selected is None:
        found = [{"grdc_id": item["station_id"] or None, "statie": item["statie"],
                  "fisier": item["fisier"]} for item in parsed]
        return {"activ": False,
                "motiv": f"Lipsește stația țintă Ceatal Izmail (GRDC {station_id}); "
                         f"am găsit {len(found)} alte exporturi.",
                "statii_gasite": found,
                "termeni": "uz necomercial; datele brute nu se redistribuie"}

    series = selected.pop("_serie")
    if len(series) < 3650:
        return {"activ": False,
                "motiv": f"fișierul {selected['fisier']} are doar {len(series)} zile valide "
                         "— seria este prea scurtă sau formatul nu este cel zilnic GRDC",
                "grdc_id": selected["station_id"] or station_id}
    dates = sorted(series)
    return {"activ": True, "statie": selected["statie"],
            "grdc_id": selected["station_id"] or station_id,
            "rau": selected["rau"], "tara": selected["tara"],
            "fisier": selected["fisier"], "raw_sha256": selected["raw_sha256"],
            "din": dates[0], "pana": dates[-1], "zile": len(series),
            "interval_declarat": selected["interval_declarat"],
            "ultima_actualizare": selected["ultima_actualizare"],
            "termeni": "uz necomercial; datele brute rămân locale și nu se redistribuie",
            "sursa": "The Global Runoff Data Centre, 56068 Koblenz, Germany",
            "parser_version": "grdc_ascii_daily_v2", "_serie": series}


# ------------------------------------------------------------- overview ----

def _latest_valid(times, values):
    today = date.today().isoformat()
    best = None
    for t, v in zip(times, values):
        if v is not None and t <= today:
            best = (t, v)
    return best


def overview():
    """Profilul longitudinal: ultimele valori din fiecare sursă, de la
    Germania până la deltă."""
    result = {"pegelonline": None, "glofas": [], "inhga": None, "errors": {}}

    try:
        pg = pegelonline_stations()
        result["pegelonline"] = {"stations": pg["data"], "stale": pg["stale"]}
    except Exception as exc:
        result["errors"]["pegelonline"] = public_error(exc)

    for pid in GLOFAS_POINTS:
        try:
            r = glofas_recent(pid, past_days=10, forecast_days=3)
            latest = _latest_valid(r["data"]["time"], r["data"]["discharge"])
            p = GLOFAS_POINTS[pid]
            result["glofas"].append({
                "id": pid, "name": p["name"], "km": p["km"],
                "country": p["country"],
                "date": latest[0] if latest else None,
                "discharge_m3s": latest[1] if latest else None,
                "tip_proba": "model_hidrologic",
                "rezolutie_spatiala_aprox_km": 5,
                "celula_model": r["data"].get("cell"),
                "stale": r["stale"],
            })
        except Exception as exc:
            result["errors"][f"glofas:{pid}"] = public_error(exc)

    try:
        b = inhga_bulletin()
        result["inhga"] = {
            **b["data"],
            "stale": b["stale"],
            "cache_age_s": b.get("cache_age_s"),
        }
    except Exception as exc:
        result["errors"]["inhga"] = public_error(exc)

    return result
