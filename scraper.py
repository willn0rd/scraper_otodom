"""
Otodom Scraper
--------------------------------------
Scrapuje ogłoszenia mieszkań z otodom.pl.
Używa curl_cffi (symuluje TLS fingerprint Chrome) + BeautifulSoup.

Wymagania:
    pip install curl_cffi beautifulsoup4

Użycie:
    python scraper.py --pages 3
    python scraper.py --pages 10 --output wyniki.csv
"""

import argparse
import csv
import random
import re
import time
import json

from datetime import datetime
from curl_cffi import requests as cf_requests
from bs4 import BeautifulSoup

# ── Stałe ──────────────────────────────────────────────────────────────────────

BASE_URL = "https://www.otodom.pl/pl/wyniki/sprzedaz/mieszkanie,rynek-wtorny/cala-polska?limit=36&ownerTypeSingleSelect=ALL&by=DEFAULT&direction=DESC"

CHROME_VERSIONS = ["chrome110", "chrome116", "chrome119", "chrome124"]

HEADERS = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8"
    }

CSV_FIELDS = [
    "id", "cena_pln", "cena_za_m2",
    "powierzchnia_m2", "liczba_pokoi",
    "miasto", "dzielnica", "latitude",
    "longitude", "data_scrape",
]

#mierzenie czasu
start_time = time.perf_counter()

# ── HTTP ────────────────────────────────────────────────────────────────────────
def get_session() -> cf_requests.Session:
    session = cf_requests.Session(impersonate=random.choice(CHROME_VERSIONS))
    session.headers.update({
        "Accept-Language": "pl-PL,pl;q=0.9,en-US;q=0.8",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Referer": "https://www.google.com/",
        "DNT": "1",
    })
    return session

session = cf_requests.Session(impersonate=random.choice(CHROME_VERSIONS))

def fetch_page(session, page: int):
    url = f"{BASE_URL}?page={page}"
    print(f"  → Strona {page}: {url}")
    try:
        resp = session.get(url, timeout=20)
        if resp.status_code == 403:
            print("  [!] 403 — spróbuj za chwilę lub użyj VPN.")
            return None
        if resp.status_code != 200:
            print(f"  [!] HTTP {resp.status_code}")
            return None
        print(f"  ✓ OK ({len(resp.text):,} znaków)".replace(",", " "))
        return BeautifulSoup(resp.text, "html.parser")
    except Exception as e:
        print(f"  [!] Błąd: {e}")
        return None

# ── Parsowanie ──────────────────────────────────────────────────────────────────

def parse_listing(article_soup) -> dict:
    data = {f: None for f in CSV_FIELDS}
    data["data_scrape"] = datetime.now().isoformat(timespec="seconds")

    # ── Miasto i dzielnica ──
    miasto_el = article_soup.select_one("[data-sentry-component='Address']")
    if miasto_el:
        miasto_text = miasto_el.get_text(strip=True)
        miasto = re.search(r"(Warszawa)|(Kraków)|(Wrocław)|(Gdańsk)|(Poznań)", miasto_text)
        if miasto:
            data["miasto"] = str(miasto.group())
            dzielnica_el = article_soup.select_one("[data-sentry-component='Address']")
            if dzielnica_el:
                dzielnica_text = dzielnica_el.get_text(strip=True)
                dzielnica = re.search(
                    r"(Bemowo)|(Białołęka)|(Bielany)|(Mokotów)|(Ochota)|(Praga-Południe)|(Praga-Północ)|(Rembertów)|(Śródmieście)|(Targówek)|(Ursus)|(Ursynów)|(Wawer)|(Wesoła)|(Wilanów)|(Włochy)|(Wola)|(Żoliborz)|"
                    r"(Stare Miasto)|(Grzegórzki)|(Prądnik Czerwony)|(Prądnik Biały)|(Krowodrza)|(Bronowice)|(Zwierzyniec)|(Dębniki)|(Łagiewniki-Borek Fałęcki)|(Swoszowice)|(Podgórze Duchackie)|(Bieżanów-Prokocim)|(Podgórze)|(Czyżyny)|(Mistrzejowice)|(Bieńczyce)|(Kocmyrzów-Luborzyca)|(Nowa Huta)|"
                    r"(Fabryczna)|(Krzyki)|(Psie Pole)|"
                    r"(Aniołki)|(Brętowo)|(Brzeźno)|(Chełm)|(Jasień)|(Kokoszki)|(Krakowiec-Górki Zachodnie)|(Letnica)|(Matarnia)|(Młyniska)|(Nowy Port)|(Oliwa)|(Olszynka)|(Orunia-Św. Wojciech-Lipce)|(Orunia Górna-Gdańsk Południe)|(Osowa)|(Piecki-Migowo)|(Przeróbka)|(Przymorze Małe)|(Przymorze Wielkie)|(Rudno)|(Siedlce)|(Stogi)|(Suchanino)|(Ujeścisko-Łostowice)|(VII Dwór)|(Wrzeszcz Dolny)|(Wrzeszcz Górny)|(Wyspa Sobieszewska)|(Zaspa-Młyniec)|(Zaspa-Rozstaje)|(Żabianka-Wejhera-Jelitkowo-Tysiąclecia)|"
                    r"(Grunwald)|(Jeżyce)|(Nowe Miasto)|(Wilda)|(Łazarz)|(Rataje)|(Piątkowo)|(Winogrady)|(Naramowice)|(Górczyn)|(Ogrody)|(Sołacz)|(Strzeszyn)|(Winiary)|(Dębiec)|(Świerczewo)|(Junikowo)|(Ławica)|(Antoninek)|(Kobylepole)|(Morasko)|(Umultowo)|(Chwaliszewo)|(Malta)",
                    dzielnica_text
                )
                if dzielnica:
                    data["dzielnica"] = str(dzielnica.group())
                else:
                    data["dzielnica"] = str("")
        else:
            data["miasto"] = str("")
            data["dzielnica"] = str("")

    # ── Cena główna ──
    for sel in [
        "span[data-sentry-element='MainPrice']",
        "[data-cy='listing-item-price']",
        "[aria-label*='cena']",
    ]:
        el = article_soup.select_one(sel)
        if el:
            digits = re.sub(r"[^\d]", "", el.get_text(strip=True))
            if digits and len(digits) >= 4:
                data["cena_pln"] = int(digits)
                break

    # ── Cena za m² ──
    for sel in [
        "span.e1petl3d2",
        "span[data-sentry-element='MainPrice'] ~ span",
        "[data-cy='listing-item-price-per-m']",
    ]:
        el = article_soup.select_one(sel)
        if el:
            txt = el.get_text(strip=True)
            if "m" in txt or "/" in txt:
                digits = re.sub(r"[^\d]", "", txt)
                if digits and len(digits) >= 3:
                    data["cena_za_m2"] = int(digits)
                    break
    # ── Koordynaty i ID ──

    if miasto:
        print("Miasto z listy - przechodzę do podstrony")

        link_el = article_soup.select_one('a[data-cy="listing-item-link"]')
        latitude = None
        longitude = None
        oferta_id = None

        if link_el:
            href = link_el.get('href')
            url_oferty = href if href.startswith('http') else "https://www.otodom.pl" + href

            try:
                time.sleep(random.uniform(0.8, 2.0))

                sub_response = session.get(url_oferty, headers=HEADERS, timeout=10)

                if sub_response.status_code == 200:
                    sub_soup = BeautifulSoup(sub_response.text, "html.parser")
                    sub_script = sub_soup.find("script", id="__NEXT_DATA__")

                    if sub_script:
                        payload = json.loads(sub_script.string)
                        page_props = payload.get('props', {}).get('pageProps', {})
                        ad_data = page_props.get('ad', {}) if isinstance(page_props, dict) else {}

                        if isinstance(ad_data, dict):
                            # Pobieranie unikalnego ID oferty
                            oferta_id = ad_data.get('publicId') or ad_data.get('id')

                            # Pobieranie współrzędnych geograficznych
                            location_data = ad_data.get('location', {})
                            if isinstance(location_data, dict):
                                coordinates = location_data.get('coordinates', {})
                                if isinstance(coordinates, dict):
                                    latitude = coordinates.get('latitude')
                                    longitude = coordinates.get('longitude')
                        else:
                            #fallback w razie gdyby ID okazało się intem
                            oferta_id = ad_data if ad_data else "Nieznane"

                    # zapisywanie wyników z podstrony
                if oferta_id:
                    data["id"] = str(oferta_id)
                else:
                    data["id"] = str("")

                if latitude and longitude:
                    data["latitude"] = float(latitude)
                    data["longitude"] = float(longitude)
                else:
                    data["latitude"] = float("")
                    data["longitude"] = float("")
            except Exception as e:
                print(f"  [Podstrona] Błąd połączenia lub parsowania: {e}")
    else:
        print("Miasto spoza listy - pomijam podstronę")

    # ── Pozostałe pola z tekstu ──
    params_text = article_soup.get_text(" ", strip=True)

    m2_match = re.search(r"(\d+[,.]?\d*)\s*m²", params_text)
    if m2_match:
        data["powierzchnia_m2"] = float(m2_match.group(1).replace(",", "."))

    # Fallback: policz cena/m² jeśli mamy oba składniki
    if data["cena_pln"] and data["powierzchnia_m2"] and not data["cena_za_m2"]:
        data["cena_za_m2"] = round(data["cena_pln"] / data["powierzchnia_m2"])

    pokoje_match = re.search(r"(\d+)\s*pok", params_text, re.IGNORECASE)
    if pokoje_match:
        data["liczba_pokoi"] = int(pokoje_match.group(1))

    return data

# ── Główna logika ───────────────────────────────────────────────────────────────

def scrape(pages: int, output: str, delay: float):
    session = get_session()
    all_listings = []

    print(f"\n{'='*55}")
    print(f"  Otodom Scraper")
    print(f"  Strony: {pages} | Wyjście: {output}")
    print(f"{'='*55}\n")

    for page_num in range(1, pages + 1):
        soup = fetch_page(session, page_num)
        if soup is None:
            continue

        articles = soup.find_all("article")
        if not articles:
            articles = soup.find_all(attrs={"data-cy": re.compile(r"listing-item", re.I)})

        print(f"  Znaleziono {len(articles)} ogłoszeń")

        for article in articles:
            all_listings.append(parse_listing(article))

        if page_num < pages:
            wait = delay + random.uniform(0.5, 2.0)
            print(f"  Czekam {wait:.1f}s...\n")
            time.sleep(wait)

    # ── Zapis CSV ───────────────────────────────────────────────────────────────
    with open(output, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(all_listings)

    print(f"\n{'='*55}")
    print(f"  ✅ Zapisano {len(all_listings)} ogłoszeń → {output}")
    print(f"{'='*55}\n")
# ── CLI ─────────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description="Scraper mieszkań z otodom.pl"
    )
    parser.add_argument("--pages", type=int, default=2,
        help="Liczba stron (domyślnie: 2, ~28 ogłoszeń/strona)")
    parser.add_argument("--output", type=str, default="mieszkania.csv",
        help="Plik wyjściowy CSV (domyślnie: mieszkania.csv)")
    parser.add_argument("--delay", type=float, default=4.5,
        help="Opóźnienie między stronami w sekundach (domyślnie: 4.5)")
    args = parser.parse_args()

    scrape(pages=args.pages, output=args.output, delay=args.delay)


if __name__ == "__main__":
    main()

end_time = time.perf_counter()
execution_time = end_time - start_time
print(f"Czas wykonania: {execution_time:.6f} sekund")
