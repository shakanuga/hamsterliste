"""Erzeugt die Sammelliste als PDF-Tabelle, ohne Zusatzpakete."""
import zlib
from datetime import date

# Zeichenbreiten der PDF-Standardschriften (Helvetica normal und fett) ab Zeichen 32
BREITEN = [[int(x) for x in t.split()] for t in ("""
    278 278 355 556 556 889 667 191 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556
    556 556 278 278 584 584 584 556 1015 667 667 722 722 667 611 778 722 278 500 667 556 833 722 778
    667 778 722 667 611 722 667 944 667 667 611 278 278 278 469 556 333 556 556 500 556 556 278 556
    556 222 222 500 222 833 556 556 556 556 333 500 278 556 500 722 500 500 500 334 260 334 584 350
    556 350 222 556 333 1000 556 556 333 1000 667 333 1000 350 611 350 350 222 222 333 333 350 556 1000
    333 1000 500 333 944 350 500 667 278 333 556 556 556 556 260 556 333 737 370 556 584 333 737 333
    400 584 333 333 333 556 537 278 333 333 365 556 834 834 834 611 667 667 667 667 667 667 1000 722
    667 667 667 667 278 278 278 278 722 722 778 778 778 778 778 584 778 722 722 722 722 667 667 611
    556 556 556 556 556 556 889 500 556 556 556 556 278 278 278 278 556 556 556 556 556 556 556 584
    611 556 556 556 556 500 556 500""", """
    278 333 474 556 556 889 722 238 333 333 389 584 278 333 278 278 556 556 556 556 556 556 556 556
    556 556 333 333 584 584 584 611 975 722 722 722 722 667 611 778 722 278 556 722 611 833 722 778
    667 778 722 667 611 722 667 944 667 667 611 333 278 333 584 556 333 556 611 556 611 556 333 611
    611 278 278 556 278 889 611 611 611 611 389 556 333 611 556 778 556 556 500 389 280 389 584 350
    556 350 278 556 500 1000 556 556 333 1000 667 333 1000 350 611 350 350 278 278 500 500 350 556 1000
    333 1000 556 333 944 350 500 667 278 333 556 556 556 556 280 556 333 737 370 556 584 333 737 333
    400 584 333 333 333 611 556 278 333 333 365 556 834 834 834 611 722 722 722 722 722 722 1000 722
    667 667 667 667 278 278 278 278 722 722 778 778 778 778 778 584 778 722 722 722 722 667 667 611
    556 556 556 556 556 556 889 556 556 556 556 556 278 278 278 278 611 611 611 611 611 611 611 584
    611 611 611 611 611 556 611 556""")]
B, H, RAND = 595, 842, 36
SPALTEN = (("Haben", 40), ("Hamster", 160), ("Serie", 88), ("Jahr", 34), ("Größe", 44), ("Niederländischer Name", 157))
SPALTEN_FOTO = (("Haben", 40), ("Foto", 70), ("Hamster", 140), ("Serie", 80), ("Jahr", 34), ("Größe", 44), ("Niederländischer Name", 115))
FOTO_B, FOTO_H = 62, 78
TITEL = {"nein": "Diese Hamster fehlen uns noch", "ja": "Diese Hamster haben wir", "": "Unsere Hamster-Sammlung"}


def breite(text, gr, fett=0):
    return sum(BREITEN[fett][max(c - 32, 0)] for c in text.encode("cp1252", "replace")) * gr / 1000


def umbrechen(text, platz, gr):
    zeilen, z = [], ""
    for wort in text.split():
        while breite(wort, gr) > platz:  # sehr langes Wort hart trennen
            n = next(i for i in range(len(wort), 0, -1) if breite(wort[:i], gr) <= platz)
            if z:
                zeilen.append(z)
                z = ""
            zeilen.append(wort[:n])
            wort = wort[n:]
        if z and breite(z + " " + wort, gr) > platz:
            zeilen.append(z)
            z = wort
        else:
            z = (z + " " + wort).strip()
    return zeilen + [z]


def schreibe(x, y, text, gr, fett=0, farbe="0.15 0.1 0.07"):
    t = text.encode("cp1252", "replace").replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")
    return f"BT {farbe} rg /F{fett + 1} {gr} Tf {x:.1f} {y:.1f} Td (".encode() + t + b") Tj ET\n"


def jpeg_masse(b):
    """Breite, Höhe und Farbkanäle eines JPEGs, None bei allem anderen."""
    i = 2
    while b[:2] == b"\xff\xd8" and i + 10 <= len(b) and b[i] == 255:
        if b[i + 1] in (0xC0, 0xC1, 0xC2):
            h, w, k = int.from_bytes(b[i + 5:i + 7], "big"), int.from_bytes(b[i + 7:i + 9], "big"), b[i + 9]
            return (w, h, k) if w and h and k in (1, 3) else None
        i += 2 + int.from_bytes(b[i + 2:i + 4], "big")
    return None


def tabelle(hamster, was="", serie="", fotos=None):
    """fotos: None = ohne Fotospalte, sonst {Hamster-Nummer: JPEG-Bytes}."""
    spalten = SPALTEN if fotos is None else SPALTEN_FOTO
    bilder = {n: (b, m) for n, b in (fotos or {}).items() if (m := jpeg_masse(b))}
    seiten, s, y = [], [], 0
    gr, zh = 9, 11.5

    def kasten(y, h, farbe):
        s.append(f"{farbe} rg {RAND} {y:.1f} {B - 2 * RAND} {h:.1f} re f\n".encode())

    def gitter(y, h):
        x = RAND
        s.append(b"0.8 0.73 0.65 RG 0.6 w\n")
        for _, b in spalten:
            s.append(f"{x} {y:.1f} {b} {h:.1f} re S\n".encode())
            x += b

    def kopf():
        nonlocal s, y
        s = []
        seiten.append(s)
        y = H - RAND
        if len(seiten) == 1:
            s.append(schreibe(RAND, y - 16, TITEL[was], 18, 1))
            info = f"{len(hamster)} Hamster" + (f", davon {sum(bool(h['habe']) for h in hamster)} vorhanden" if not was else "") + (f", Serie {serie}" if serie else "") + f", Stand {date.today():%d.%m.%Y}"
            s.append(schreibe(RAND, y - 32, info, 10))
            y -= 44
        y -= 20
        kasten(y, 20, "0.65 0.29 0.07")
        gitter(y, 20)
        x = RAND
        for t, b in spalten:
            s.append(schreibe(x + 5, y + 6.5, t, gr, 1, "1 1 1"))
            x += b

    kopf()
    for nr, h in enumerate(hamster):
        werte = ("", h["name"], h["serie"], str(h["jahr"] or ""), f"{h['groesse']} cm" if h["groesse"] else "", h["original"])
        if fotos is not None:
            werte = ("", *werte)
        zellen = [umbrechen(t, b - 10, gr) for t, (_, b) in zip(werte, spalten)]
        hoehe = max(map(len, zellen)) * zh + 5.5
        if h["id"] in bilder:
            hoehe = max(hoehe, FOTO_H + 6)
        if y - hoehe < RAND + 16:
            kopf()
        y -= hoehe
        if h["habe"] and not was:
            kasten(y, hoehe, "0.88 0.95 0.89")
        elif nr % 2:
            kasten(y, hoehe, "0.985 0.96 0.925")
        gitter(y, hoehe)
        kx, ky = RAND + 15.5, y + hoehe / 2 - 4.5
        s.append(f"0.35 0.27 0.2 RG 0.8 w {kx} {ky:.1f} 9 9 re S\n".encode())
        if h["habe"]:
            s.append(f"0.1 0.45 0.22 RG 1.7 w {kx + 1.8} {ky + 4.5:.1f} m {kx + 3.8} {ky + 2:.1f} l {kx + 7.5} {ky + 7.2:.1f} l S\n".encode())
        if h["id"] in bilder:
            fw, fh, _ = bilder[h["id"]][1]
            f = min(FOTO_B / fw, FOTO_H / fh)
            fx, fy = RAND + spalten[0][1] + (spalten[1][1] - fw * f) / 2, y + (hoehe - fh * f) / 2
            s.append(f"q {fw * f:.2f} 0 0 {fh * f:.2f} {fx:.2f} {fy:.2f} cm /B{h['id']} Do Q\n".encode())
        x = RAND
        for z, (_, b) in zip(zellen, spalten):
            oben = y + hoehe - 3 - gr
            if h["id"] in bilder:  # Text neben dem Foto mittig
                oben -= (hoehe - len(z) * zh - 5.5) / 2
            for n, t in enumerate(z):
                if t:
                    s.append(schreibe(x + 5, oben - n * zh, t, gr))
            x += b
    for n, t in enumerate(seiten, 1):
        fuss = f"Seite {n} von {len(seiten)}"
        t.append(schreibe(B - RAND - breite(fuss, 8), RAND - 8, fuss, 8))

    obj = [b"<</Type/Catalog/Pages 2 0 R/Lang(de)>>", b"",
           b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica/Encoding/WinAnsiEncoding>>",
           b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica-Bold/Encoding/WinAnsiEncoding>>"]
    xobj = []
    for n, (b, (w, h, k)) in bilder.items():
        obj.append(b"<</Type/XObject/Subtype/Image/Width %d/Height %d/ColorSpace/%s/BitsPerComponent 8/Filter/DCTDecode/Length %d>>stream\n"
                   % (w, h, b"DeviceGray" if k == 1 else b"DeviceRGB", len(b)) + b + b"\nendstream")
        xobj.append(b"/B%d %d 0 R" % (n, len(obj)))
    xobj = b"/XObject<<" + b"".join(xobj) + b">>" if xobj else b""
    kinder = []
    for t in seiten:
        d = zlib.compress(b"".join(t))
        obj.append(b"<</Length %d/Filter/FlateDecode>>stream\n" % len(d) + d + b"\nendstream")
        obj.append(b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 %d %d]/Contents %d 0 R/Resources<</Font<</F1 3 0 R/F2 4 0 R>>%s>>>>" % (B, H, len(obj), xobj))
        kinder.append(b"%d 0 R" % len(obj))
    obj[1] = b"<</Type/Pages/Count %d/Kids[" % len(kinder) + b" ".join(kinder) + b"]>>"
    aus, orte = b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n", []
    for n, o in enumerate(obj, 1):
        orte.append(len(aus))
        aus += b"%d 0 obj\n" % n + o + b"\nendobj\n"
    xref = len(aus)
    aus += b"xref\n0 %d\n0000000000 65535 f \n" % (len(obj) + 1) + b"".join(b"%010d 00000 n \n" % o for o in orte)
    return aus + b"trailer<</Size %d/Root 1 0 R>>\nstartxref\n%d\n%%EOF\n" % (len(obj) + 1, xref)
