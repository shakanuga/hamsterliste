"""Hamsterliste: kleine Sammel-Checkliste. Braucht nur Python, keine Zusatzpakete."""
import base64, json, os, re, secrets, sqlite3, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

import pdf

HIER = Path(__file__).parent
DATEN = Path(os.environ.get("DATEN", "/data"))
BILDER = DATEN / "bilder"
PORT = int(os.environ.get("PORT", "8080"))
MAX_BILD = 6 * 1024 * 1024
MAX_FOTOS = 40 * 1024 * 1024
FELDER = ("name", "serie", "original", "notiz")
SPERRE = threading.Lock()
STATISCH = {"/": ("index.html", "text/html; charset=utf-8"),
            "/icon.png": ("icon.png", "image/png"),
            "/manifest.json": ("manifest.json", "application/manifest+json")}


class Fehler(Exception):
    def __init__(self, status, text):
        self.status, self.text = status, text


def db():
    c = sqlite3.connect(DATEN / "hamster.db", timeout=10)
    c.row_factory = sqlite3.Row
    return c


def einrichten():
    BILDER.mkdir(parents=True, exist_ok=True)
    c = db()
    with c:
        c.execute("""CREATE TABLE IF NOT EXISTS hamster(
            id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, serie TEXT NOT NULL,
            jahr INTEGER, groesse INTEGER, original TEXT NOT NULL DEFAULT '',
            notiz TEXT NOT NULL DEFAULT '', habe INTEGER NOT NULL DEFAULT 0, bild TEXT)""")
        c.execute("CREATE TABLE IF NOT EXISTS info(schluessel TEXT PRIMARY KEY)")
        if not c.execute("SELECT 1 FROM info WHERE schluessel='katalog'").fetchone():
            serie = ""
            for z in (HIER / "katalog.txt").read_text("utf-8").splitlines():
                if z.startswith("# "):
                    serie = z[2:]
                elif z.strip():
                    t = (z.split("|") + [""] * 5)[:5]
                    gr = None if t[2] == "-" else int(t[2] or 27)
                    c.execute("INSERT INTO hamster(name,serie,jahr,groesse,original,notiz) VALUES(?,?,?,?,?,?)",
                              (t[0], serie, int(t[1]) if t[1] else None, gr, t[3], t[4]))
            c.execute("INSERT INTO info VALUES('katalog')")
    c.close()


def pruefen(d, neu):
    if not isinstance(d, dict):
        raise Fehler(400, "Ungültige Daten")
    w = {}
    for f in FELDER:
        if f in d:
            if not isinstance(d[f], str) or len(d[f]) > 300:
                raise Fehler(400, "Text ist zu lang oder ungültig")
            w[f] = d[f].strip()
    for f, a, b in (("jahr", 1990, 2100), ("groesse", 1, 500)):
        if f in d:
            v = d[f]
            if v is not None and (type(v) is not int or not a <= v <= b):
                raise Fehler(400, "Jahr oder Größe ist ungültig")
            w[f] = v
    if "habe" in d:
        if type(d["habe"]) is not bool:
            raise Fehler(400, "Ungültiger Haken")
        w["habe"] = int(d["habe"])
    for f in ("name", "serie"):
        if (neu and not w.get(f)) or w.get(f) == "":
            raise Fehler(400, "Name und Serie dürfen nicht leer sein")
    if not w:
        raise Fehler(400, "Keine Daten")
    return w


class Seite(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 60

    def senden(self, status, inhalt=b"", typ="application/json", cache="no-store"):
        if not isinstance(inhalt, bytes):
            inhalt = json.dumps(inhalt, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(inhalt)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(inhalt)

    def koerper(self, maximum):
        # Eigener Header: fremde Webseiten können so nichts verändern.
        if self.headers.get("X-Hamster") != "1":
            self.close_connection = True
            raise Fehler(403, "Nicht erlaubt")
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = -1
        if not 0 <= n <= maximum:
            self.close_connection = True
            raise Fehler(413, "Die Datei ist zu groß")
        return self.rfile.read(n)

    def liste_pdf(self, fotos=None):
        q = parse_qs(self.path.partition("?")[2])
        was, serie = q.get("was", [""])[0], q.get("serie", [""])[0]
        if was not in pdf.TITEL:
            raise Fehler(400, "Ungültige Auswahl")
        c = db()
        try:
            alle = [dict(z) for z in c.execute("SELECT * FROM hamster ORDER BY id")]
        finally:
            c.close()
        folge = list(dict.fromkeys(h["serie"] for h in alle))
        liste = [h for h in alle if (not serie or h["serie"] == serie)
                 and (not was or bool(h["habe"]) == (was == "ja"))]
        liste.sort(key=lambda h: folge.index(h["serie"]))
        if fotos is not None:
            fotos = {h["id"]: fotos[h["id"]] for h in liste if h["id"] in fotos}
        return self.senden(200, pdf.tabelle(liste, was, serie, fotos), "application/pdf")

    def bearbeiten(self):
        pfad = self.path.split("?")[0]
        m = self.command
        if m == "GET":
            if pfad in STATISCH:
                datei, typ = STATISCH[pfad]
                return self.senden(200, (HIER / "static" / datei).read_bytes(), typ, "no-cache")
            if pfad == "/api/hamster":
                c = db()
                try:
                    zeilen = [dict(r) for r in c.execute("SELECT * FROM hamster ORDER BY id")]
                finally:
                    c.close()
                return self.senden(200, zeilen)
            if pfad == "/api/liste.pdf":
                return self.liste_pdf()
            if re.fullmatch(r"/bilder/[0-9]+-[0-9a-f]{12}\.jpg", pfad):
                b = BILDER / pfad.rsplit("/", 1)[1]
                if b.is_file():
                    return self.senden(200, b.read_bytes(), "image/jpeg", "private, max-age=31536000, immutable")
            raise Fehler(404, "Nicht gefunden")

        if m == "POST" and pfad == "/api/liste.pdf":  # verkleinerte Fotos kommen vom Browser mit
            try:
                fotos = {int(n): base64.b64decode(b, validate=True) for n, b in json.loads(self.koerper(MAX_FOTOS)).items()}
            except (ValueError, TypeError, AttributeError):
                raise Fehler(400, "Ungültige Fotos")
            return self.liste_pdf(fotos)
        roh = self.koerper(MAX_BILD if pfad.endswith("/bild") else 10000)
        treffer = re.fullmatch(r"/api/hamster(?:/(\d{1,9})(/bild)?)?", pfad)
        if not treffer:
            raise Fehler(404, "Nicht gefunden")
        nr, bild = treffer.group(1), treffer.group(2)
        werte = None
        if not bild and m in ("POST", "PATCH"):
            try:
                werte = pruefen(json.loads(roh), m == "POST")
            except ValueError:
                raise Fehler(400, "Ungültige Daten")
        alt = None
        with SPERRE:
            c = db()
            try:
                with c:
                    if nr:
                        z = c.execute("SELECT * FROM hamster WHERE id=?", (nr,)).fetchone()
                        if not z:
                            raise Fehler(404, "Diesen Hamster gibt es nicht mehr")
                    if m == "POST" and not nr:
                        nr = c.execute(f"INSERT INTO hamster({','.join(werte)}) VALUES({','.join('?' * len(werte))})",
                                       tuple(werte.values())).lastrowid
                    elif m == "PATCH" and nr and not bild:
                        c.execute(f"UPDATE hamster SET {','.join(k + '=?' for k in werte)} WHERE id=?",
                                  (*werte.values(), nr))
                    elif m == "PUT" and bild:
                        if not roh.startswith(b"\xff\xd8\xff"):
                            raise Fehler(400, "Das ist kein gültiges Foto")
                        name = f"{nr}-{secrets.token_hex(6)}.jpg"
                        (BILDER / name).write_bytes(roh)
                        c.execute("UPDATE hamster SET bild=? WHERE id=?", (name, nr))
                        alt = z["bild"]
                    elif m == "DELETE" and nr:
                        c.execute("UPDATE hamster SET bild=NULL WHERE id=?" if bild
                                  else "DELETE FROM hamster WHERE id=?", (nr,))
                        alt = z["bild"]
                    else:
                        raise Fehler(405, "Nicht erlaubt")
                neu = c.execute("SELECT * FROM hamster WHERE id=?", (nr,)).fetchone()
            finally:
                c.close()
            if alt:
                (BILDER / alt).unlink(missing_ok=True)
        self.senden(200, dict(neu) if neu else {"ok": True})

    def do_GET(self):
        try:
            self.bearbeiten()
        except Fehler as f:
            self.senden(f.status, {"fehler": f.text})
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            self.close_connection = True
        except Exception as e:
            print("Fehler:", repr(e), flush=True)
            self.senden(500, {"fehler": "Da ist etwas schiefgelaufen"})

    do_POST = do_PATCH = do_PUT = do_DELETE = do_GET

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    einrichten()
    print(f"Hamsterliste läuft auf Port {PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", PORT), Seite).serve_forever()
