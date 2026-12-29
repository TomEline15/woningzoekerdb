import json
import os
import re
from datetime import datetime
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

# Jouw eisen
MAX_PRIJS = 550000
MIN_SLAAPKAMERS = 2
TOEGESTANE_PLAATSEN = ["den bosch", "'s-hertogenbosch", "s-hertogenbosch"]

# Woorden die aangeven dat het een appartement is (deze slaan we over)
UITGESLOTEN_TYPES = [
    "appartement",
    "bovenwoning",
    "benedenwoning",
    "studio",
    "maisonnette",
    "penthouse",
    "galerijflat",
    "portiekflat",
    "etage",
]

# Jouw 15 makelaars
MAKELAARS = [
    {"naam": "Boumij Makelaars", "url": "https://boumij.nl/koop/"},
    {"naam": "AMB Makelaars", "url": "https://www.amb-makelaars.nl/aanbod"},
    {"naam": "VDH Wonen", "url": "https://www.vdhwonen.nl/aanbod/"},
    {"naam": "Viermakelaars", "url": "https://www.viermakelaars.nl/woningaanbod/"},
    {"naam": "Staete Makelaars", "url": "https://www.staete.nl/aanbod"},
    {"naam": "HRS Makelaars", "url": "https://hrs.nl/wonen"},
    {"naam": "Raadhuys Makelaars", "url": "https://www.raadhuysmakelaars.nl/woningaanbod/"},
    {"naam": "vb&t Makelaars", "url": "https://vbtmakelaars.nl/"},
    {"naam": "Bighelaardij Makelaars", "url": "https://www.bighelaardij.nl/aanbod"},
    {"naam": "De Huyzerij", "url": "https://www.dehuyzerij.nl/aanbod/"},
    {"naam": "Woonaccent Den Bosch", "url": "https://www.woonaccentdenbosch.nl/aanbod/"},
    {"naam": "Het Waare Huis", "url": "https://www.hetwaarehuis.nl/aanbod/"},
    {"naam": "Makelaarsoord", "url": "https://makelaarsoord.nl/aanbod/"},
    {"naam": "10+ Makelaars", "url": "https://www.10plusmakelaars.nl/aanbod/"},
    {"naam": "De Koster Makelaars", "url": "http://www.dekostermakelaars.nl/aanbod/"},
]

HIST_FILE = "geziene_woningen.json"
HTML_FILE = "index.html"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


def parse_prijs(tekst):
    match = re.search(r"€\s*([0-9]{1,3}(?:\.[0-9]{3})+)", tekst)
    if match:
        return int(match.group(1).replace(".", ""))
    return None


def parse_slaapkamers(tekst):
    m = re.search(r"(\d+)\s*slaapkamer", tekst, re.IGNORECASE)
    if m:
        return int(m.group(1))
    m_k = re.search(r"(\d+)\s*kamer", tekst, re.IGNORECASE)
    if m_k:
        totaal = int(m_k.group(1))
        return max(0, totaal - 1)
    return None


def parse_m2(tekst):
    m = re.search(r"(\d{2,3})\s*m(?:²|2)", tekst, re.IGNORECASE)
    return int(m.group(1)) if m else None


def zoek_foto(element, basis_url):
    kandidaten = [element]
    huidig = element
    for _ in range(3):
        if huidig.parent:
            huidig = huidig.parent
            kandidaten.append(huidig)

    for blok in kandidaten:
        img = blok.find("img")
        if img:
            src = img.get("data-src") or img.get("data-lazy-src") or img.get("src")
            if src and not src.startswith("data:image"):
                return urljoin(basis_url, src)
    return None


def laad_geschiedenis():
    if os.path.exists(HIST_FILE):
        with open(HIST_FILE, "r", encoding="utf-8") as f:
            return set(json.load(f))
    return set()


def sla_geschiedenis_op(urls):
    with open(HIST_FILE, "w", encoding="utf-8") as f:
        json.dump(sorted(list(urls)), f, ensure_ascii=False, indent=2)


def scrape_makelaar(makelaar):
    woningen = []
    try:
        r = requests.get(makelaar["url"], headers=HEADERS, timeout=15)
        r.raise_for_status()
        soup = BeautifulSoup(r.content, "html.parser")

        gezien_links = set()
        for a in soup.find_all("a", href=True):
            tekst = " ".join(a.get_text(" ", strip=True).split())
            if len(tekst) < 15 or "€" not in tekst:
                continue

            prijs = parse_prijs(tekst)
            if not prijs or prijs < 100000 or prijs > MAX_PRIJS:
                continue

            tekst_lower = tekst.lower()
            full_url = urljoin(makelaar["url"], a["href"])
            url_lower = full_url.lower()

            if not any(p in tekst_lower for p in TOEGESTANE_PLAATSEN):
                continue

            if any(t in tekst_lower or t in url_lower for t in UITGESLOTEN_TYPES):
                continue

            if any(woord in tekst_lower for woord in ["verkocht", "onder bod", "verhuurd"]):
                continue

            slaapkamers = parse_slaapkamers(tekst)
            if slaapkamers is not None and slaapkamers < MIN_SLAAPKAMERS:
                continue

            if full_url in gezien_links:
                continue
            gezien_links.add(full_url)

            foto_url = zoek_foto(a, makelaar["url"])

            woningen.append({
                "makelaar": makelaar["naam"],
                "titel": tekst[:90] + ("..." if len(tekst) > 90 else ""),
                "prijs": prijs,
                "slaapkamers": slaapkamers if slaapkamers is not None else "Onbekend (check site)",
                "m2": parse_m2(tekst),
                "url": full_url,
                "foto": foto_url,
            })
        print(f"[OK] {makelaar['naam']}: {len(woningen)} huizen gevonden binnen eisen")
    except Exception as e:
        print(f"[FOUT] {makelaar['naam']}: {e
