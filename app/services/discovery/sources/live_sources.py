"""Live discovery adapters for public event platforms."""

from __future__ import annotations

import json
import re
import time
from datetime import date as dt_date
from datetime import datetime
from typing import Iterable
from typing import Optional
from urllib.parse import quote_plus
from urllib.parse import urljoin
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright

from app.schemas.discovery import DiscoveredEvent
from app.services.discovery.sources.base import BaseEventSource


def _dedupe_strings(values: Iterable[str]) -> tuple[str, ...]:
    """Return unique non-empty strings in insertion order."""
    cleaned = [value.strip() for value in values if value and value.strip()]
    return tuple(dict.fromkeys(cleaned))


def _seasonal_keywords() -> tuple[str, ...]:
    """Return seasonal keywords that help surface timely events."""
    current_month = datetime.now().month
    base_keywords = [
        "festival",
        "event",
        "business event",
        "corporate event",
        "congres",
        "conferentie",
        "expo",
        "beurs",
        "summit",
        "networking",
    ]
    if current_month in {1, 2, 3, 4}:
        return _dedupe_strings(base_keywords + ["pasen", "paas", "paaspop", "lente", "voorjaar", "koningsdag"])
    if current_month in {5, 6, 7, 8}:
        return _dedupe_strings(base_keywords + ["zomer", "summer", "outdoor", "food festival", "city festival"])
    if current_month in {9, 10}:
        return _dedupe_strings(base_keywords + ["najaarsbeurs", "herfst", "conference", "kick-off", "award show"])
    return _dedupe_strings(base_keywords + ["winter", "kerstmarkt", "nieuwjaar", "eindejaarsfeest"])


def _discovery_search_keywords() -> tuple[str, ...]:
    """Return broad event and business-intent keywords for B&L Productions."""
    return _dedupe_strings(
        (
            *_seasonal_keywords(),
            "festival",
            "muziekfestival",
            "food festival",
            "bierfestival",
            "wijnfestival",
            "dance event",
            "party",
            "club event",
            "afterparty",
            "city event",
            "open dag",
            "open avond",
            "merkactivatie",
            "brand activation",
            "product launch",
            "store opening",
            "opening",
            "jubileum",
            "personeelsevent",
            "bedrijfsfeest",
            "corporate event",
            "award show",
            "gala",
            "summit",
            "congres",
            "conference",
            "beurs",
            "trade show",
            "expo",
            "networking",
            "startup event",
            "investment week",
            "investment",
            "vastgoed event",
            "retail event",
            "horeca event",
            "beauty event",
            "marketing event",
            "community event",
            "sponsor event",
            "proef",
            "keifoutparty",
            "rotterdam investment week",
            "paaspop",
        )
    )


def _discovery_city_paths() -> tuple[str, ...]:
    """Return a broad set of Dutch and nearby city scopes."""
    return (
        "netherlands--amsterdam",
        "netherlands--rotterdam",
        "netherlands--utrecht",
        "netherlands--den-haag",
        "netherlands--eindhoven",
        "netherlands--groningen",
        "netherlands--breda",
        "netherlands--arnhem",
        "netherlands--nijmegen",
        "netherlands--haarlem",
        "netherlands--tilburg",
        "netherlands--maastricht",
        "netherlands--zwolle",
        "netherlands--den-bosch",
        "netherlands--leeuwarden",
        "netherlands",
    )


def _meetup_locations() -> tuple[str, ...]:
    """Return a broad set of Meetup location scopes."""
    return (
        "nl--Amsterdam",
        "nl--Rotterdam",
        "nl--Utrecht",
        "nl--Den-Haag",
        "nl--Eindhoven",
        "nl--Groningen",
        "nl--Breda",
        "nl--Arnhem",
        "nl--Nijmegen",
        "nl--Tilburg",
        "nl--Maastricht",
        "nl--Zwolle",
        "nl--Netherlands",
    )


def _eventbrite_listing_urls() -> tuple[str, ...]:
    """Build a broader set of Eventbrite listing URLs across Dutch cities and keywords."""
    city_paths = _discovery_city_paths()
    urls = [f"https://www.eventbrite.com/d/{city_path}/events/" for city_path in city_paths]
    for keyword in _discovery_search_keywords():
        keyword_slug = quote_plus(keyword.replace(" ", "-"))
        urls.append(f"https://www.eventbrite.com/d/netherlands/events--{keyword_slug}/")
    return _dedupe_strings(urls)


def _meetup_listing_urls() -> tuple[str, ...]:
    """Build a broader set of Meetup search URLs across locations and seasonal intents."""
    locations = _meetup_locations()
    keywords = _dedupe_strings(
        (
            "events",
            "festival",
            "marketing",
            "business",
            "networking",
            "startup",
            "retail",
            "horeca",
            "beauty",
            "corporate event",
            "community",
            *_discovery_search_keywords(),
        )
    )
    urls: list[str] = []
    for location in locations:
        for keyword in keywords:
            urls.append(f"https://www.meetup.com/find/?keywords={quote_plus(keyword)}&location={location}")
    return _dedupe_strings(urls)


def _evenementen_nl_listing_urls() -> tuple[str, ...]:
    """Build broad but practical nationwide evenementen.nl harvesting URLs with event-first intent."""
    city_params = (
        ("Nederland", "5.291266", "52.132633"),
        ("Utrecht", "5.1229572", "52.09192549999999"),
        ("Amersfoort", "5.3878266", "52.1561113"),
        ("Hilversum", "5.1768978", "52.2291696"),
        ("Nieuwegein", "5.0801226", "52.0291675"),
        ("Amsterdam", "4.9041389", "52.3675734"),
        ("Rotterdam", "4.4777325", "51.9244201"),
        ("Den Haag", "4.3006999", "52.0704978"),
        ("Eindhoven", "5.4697225", "51.44164199999999"),
        ("Arnhem", "5.9111115", "51.9851034"),
        ("Nijmegen", "5.85278", "51.84257485000001"),
        ("Zwolle", "6.0943765", "52.5167747"),
        ("Den Bosch", "5.3036743", "51.6978162"),
        ("Breda", "4.776829999999999", "51.5719149"),
        ("Groningen", "6.566501799999999", "53.2193835"),
        ("Maastricht", "5.6909725", "50.8513682"),
        ("Leiden", "4.49701", "52.1601144"),
        ("Haarlem", "4.6462194", "52.3873878"),
        ("Tilburg", "5.0919143", "51.555511"),
        ("Almere", "5.2647016", "52.3507849"),
        ("Leeuwarden", "5.7999133", "53.2012334"),
        ("Apeldoorn", "5.9699231", "52.2111573"),
        ("Enschede", "6.8957915", "52.2215372"),
        ("Delft", "4.3570677", "52.0115769"),
    )
    type_params = ("", "festivals", "business-events", "beurzen", "congressen", "muziek-events", "horeca", "events")
    searchstrings = (
        "",
        "festival",
        "congres",
        "beurs",
        "zakelijk",
        "horeca",
        "networking",
        "food festival",
        "bedrijfsevent",
        "lancering",
        "business club",
        "bedrijfsevenement",
        "corporate event",
        "merkactivatie",
        "aftermovie",
        "foodtruck festival",
        "horeca festival",
        "trade show",
        "summit",
        "expo",
        "vakbeurs",
        "bedrijfsfeest",
        "personeelsevent",
        "klantevent",
        "opening",
        "brand activation",
        "festival agenda",
        "event agenda",
        "live event",
        "relatie event",
        "network borrel",
        "klantendag",
        "trade fair",
        "publieksevenement",
        "experience event",
    )
    high_intent_types = ("", "festivals", "business-events", "beurzen", "congressen", "horeca", "events")
    urls: list[str] = []

    # 1) Brede stadslijsten zonder extra zoekterm: goed voor volume per regio.
    for city, longitude, latitude in city_params:
        for event_type in type_params:
            for page in range(1, 31):
                urls.append(
                    "https://evenementen.nl/searchresults"
                    f"?searchstring=&location={quote_plus(city)}"
                    f"&long={longitude}&lat={latitude}&range=60&type={event_type}&events=3&page={page}"
                )

    # 2) Landelijke zoektermen zonder subtypebeperking: eerst breed oogsten, dan streng filteren.
    for searchstring in searchstrings:
        for page in range(1, 26):
            urls.append(
                "https://evenementen.nl/searchresults"
                f"?searchstring={quote_plus(searchstring)}&location=&long=&lat=&range=175&type=&events=3&page={page}"
            )

    # 3) Hoog-intente combinaties landelijk: extra focus op commerciële eventtypen.
    for event_type in high_intent_types:
        for searchstring in searchstrings:
            for page in range(1, 16):
                urls.append(
                    "https://evenementen.nl/searchresults"
                    f"?searchstring={quote_plus(searchstring)}&location=&long=&lat=&range=175&type={event_type}&events=3&page={page}"
                )
    return _dedupe_strings(urls)


class LiveHTMLSource(BaseEventSource):
    """Generic helper for listing/detail scraping on public event sites."""

    source_name = "live_html_source"
    listing_urls: tuple[str, ...] = ()
    allowed_domains: tuple[str, ...] = ()
    link_selectors: tuple[str, ...] = ("a[href]",)
    force_browser_for_listing: bool = False
    force_browser_for_detail: bool = False
    timeout_seconds: int = 10
    max_detail_urls: int = 3
    fetch_attempts: int = 4
    retry_sleep_seconds: float = 0.5
    browser_fallback_on_failure: bool = True

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Fetch listing pages, follow detail URLs and extract normalized events."""
        self.last_fetch_errors = []
        detail_urls: list[str] = []
        for listing_url in self.listing_urls:
            html = self._fetch_html(listing_url, use_browser=self.force_browser_for_listing)
            if not html:
                continue
            detail_urls.extend(self._extract_listing_urls(listing_url, html))

        unique_urls = list(dict.fromkeys(detail_urls))
        events: list[DiscoveredEvent] = []
        for detail_url in unique_urls[: self.max_detail_urls]:
            event = self._extract_event_from_detail(detail_url)
            if event is not None:
                events.append(event)

        self.logger.info(
            "events_found",
            extra={"source": self.source_name, "listing_count": len(self.listing_urls), "events_found": len(events)},
        )
        return events

    def _fetch_html(self, url: str, *, use_browser: bool = False) -> Optional[str]:
        """Fetch a page either via requests or Playwright."""
        cache = getattr(self, "_html_cache", None)
        if cache is None:
            cache = {}
            self._html_cache = cache
        cache_key = (url, use_browser)
        if cache_key in cache:
            return cache[cache_key]

        last_error: Optional[Exception] = None
        for attempt in range(1, self.fetch_attempts + 1):
            try:
                if use_browser:
                    with sync_playwright() as playwright:
                        browser = playwright.chromium.launch(headless=True)
                        page = browser.new_page()
                        page.goto(url, wait_until="networkidle", timeout=self.timeout_seconds * 1000)
                        html = page.content()
                        browser.close()
                else:
                    response = requests.get(url, timeout=self.timeout_seconds, headers={"User-Agent": "Mozilla/5.0"})
                    response.raise_for_status()
                    html = response.text
                cache[cache_key] = html
                return html
            except Exception as exc:
                last_error = exc
                if attempt < self.fetch_attempts:
                    time.sleep(self.retry_sleep_seconds)

        if not use_browser and self.browser_fallback_on_failure:
            return self._fetch_html(url, use_browser=True)

        error_text = str(last_error) if last_error else "onbekende fout"
        self.last_fetch_errors.append({"url": url, "error": error_text})
        self.logger.info(
            "source_fetch_failed",
            extra={"source": self.source_name, "url": url, "error": error_text, "use_browser": use_browser},
        )
        return None

    def _extract_listing_urls(self, listing_url: str, html: str) -> list[str]:
        """Extract plausible detail page URLs from a listing page."""
        soup = BeautifulSoup(html, "html.parser")
        urls: list[str] = []
        for selector in self.link_selectors:
            for anchor in soup.select(selector):
                href = anchor.get("href")
                if not href:
                    continue
                absolute = urljoin(listing_url, href)
                if self._is_relevant_event_url(absolute):
                    urls.append(absolute)
        return urls

    def _is_relevant_event_url(self, url: str) -> bool:
        """Keep only URLs that plausibly represent event detail pages."""
        return any(domain in url for domain in self.allowed_domains) and any(
            token in url.lower()
            for token in ("event", "events", "festival", "agenda", "summit", "expo", "meetup", "/e/")
        )

    def _extract_event_from_detail(self, detail_url: str) -> Optional[DiscoveredEvent]:
        """Extract normalized event fields from a detail page."""
        html = self._fetch_html(detail_url, use_browser=self.force_browser_for_detail)
        if not html:
            return None

        soup = BeautifulSoup(html, "html.parser")
        ld_event = self._extract_json_ld_event(soup)

        name = self._pick_text(
            self._ld_value(ld_event, "name"),
            self._meta_content(soup, "og:title"),
            self._text(soup, "h1"),
            self._text(soup, "[itemprop='name']"),
        )
        start_date = self._parse_date(
            self._ld_value(ld_event, "startDate") or self._time_datetime(soup) or self._extract_page_date_text(soup)
        )
        if not name or not start_date:
            return None

        end_date = self._parse_date(self._ld_value(ld_event, "endDate"))
        description = self._pick_text(
            self._ld_value(ld_event, "description"),
            self._meta_content(soup, "description"),
            self._meta_content(soup, "og:description"),
        )
        location_name = self._pick_text(
            self._ld_nested_value(ld_event, "location", "name"),
            self._text(soup, "[itemprop='location']"),
            self._text(soup, ".location"),
        )
        address_locality = self._pick_text(
            self._ld_nested_value(ld_event, "location", "addressLocality"),
            self._ld_nested_value(ld_event, "location", "address", "addressLocality"),
        )
        address_country = self._pick_text(
            self._ld_nested_value(ld_event, "location", "addressCountry"),
            self._ld_nested_value(ld_event, "location", "address", "addressCountry"),
        )
        organizer_name = self._pick_text(
            self._ld_nested_value(ld_event, "organizer", "name"),
            self._text(soup, "[itemprop='organizer']"),
        )
        organizer_website = self._pick_text(
            self._ld_nested_value(ld_event, "organizer", "url"),
            self._extract_organizer_url(soup),
        )
        ticket_price = self._parse_price(
            self._ld_nested_value(ld_event, "offers", "price") or self._extract_price_text(soup)
        )

        location = self._build_location(location_name, address_locality, address_country)
        return DiscoveredEvent(
            name=name,
            date=start_date,
            end_date=end_date,
            location=location,
            organizer=organizer_name,
            organizer_website=organizer_website,
            source_url=detail_url,
            description=description,
            attendance=self._estimate_attendance(description),
            event_type=self._infer_event_type(name, description),
            country=address_country,
            city=address_locality,
            source_name=self.source_name,
        )

    def _extract_json_ld_event(self, soup: BeautifulSoup) -> dict[str, object]:
        """Return the first schema.org Event object found on a page."""
        for script in soup.select("script[type='application/ld+json']"):
            raw = script.string or script.get_text(strip=True)
            if not raw:
                continue
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                continue
            event = self._find_event_object(payload)
            if event:
                return event
        return {}

    def _find_event_object(self, payload: object) -> dict[str, object]:
        """Search a JSON-LD payload for an Event object."""
        if isinstance(payload, dict):
            payload_type = payload.get("@type")
            if self._is_event_type(payload_type):
                return payload
            for value in payload.values():
                match = self._find_event_object(value)
                if match:
                    return match
        if isinstance(payload, list):
            for item in payload:
                match = self._find_event_object(item)
                if match:
                    return match
        return {}

    def _is_event_type(self, payload_type: object) -> bool:
        """Return whether a schema type should be treated as an event-like object."""
        if isinstance(payload_type, str):
            lowered = payload_type.lower()
            return "event" in lowered or "festival" in lowered
        if isinstance(payload_type, list):
            return any(
                isinstance(item, str) and ("event" in item.lower() or "festival" in item.lower())
                for item in payload_type
            )
        return False

    def _ld_value(self, payload: dict[str, object], key: str) -> Optional[str]:
        """Read a simple JSON-LD string value."""
        value = payload.get(key)
        return value if isinstance(value, str) else None

    def _ld_nested_value(self, payload: dict[str, object], *keys: str) -> Optional[str]:
        """Read a nested JSON-LD string value."""
        value: object = payload
        for key in keys:
            if isinstance(value, dict):
                value = value.get(key)
            else:
                return None
        return value if isinstance(value, str) else None

    def _meta_content(self, soup: BeautifulSoup, name: str) -> Optional[str]:
        """Read meta tag content by property or name."""
        node = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        return node.get("content") if node else None

    def _text(self, soup: BeautifulSoup, selector: str) -> Optional[str]:
        """Read stripped text from a CSS selector."""
        node = soup.select_one(selector)
        return node.get_text(" ", strip=True) if node else None

    def _time_datetime(self, soup: BeautifulSoup) -> Optional[str]:
        """Read a datetime attribute from a time element."""
        node = soup.select_one("time[datetime]")
        return node.get("datetime") if node else None

    def _pick_text(self, *values: Optional[str]) -> Optional[str]:
        """Return the first non-empty text candidate."""
        for value in values:
            if value and value.strip():
                return value.strip()
        return None

    def _parse_date(self, value: Optional[str]) -> Optional[datetime.date]:
        """Parse a best-effort date string."""
        if not value:
            return None
        cleaned = value.replace("Z", "+00:00")
        for parser in (
            lambda item: datetime.fromisoformat(item).date(),
            lambda item: datetime.strptime(item[:10], "%Y-%m-%d").date(),
        ):
            try:
                return parser(cleaned)
            except Exception:
                continue
        dutch_date = self._parse_dutch_date(cleaned)
        if dutch_date:
            return dutch_date
        return None

    def _extract_page_date_text(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract a human-readable date candidate from visible page text."""
        text = soup.get_text(" ", strip=True)
        english_match = re.search(
            r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)?\s*,?\s*"
            r"([a-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?\,?\s+(\d{4})",
            text,
            flags=re.IGNORECASE,
        )
        if english_match:
            month_name, day, year = english_match.groups()
            months = {
                "january": 1,
                "february": 2,
                "march": 3,
                "april": 4,
                "may": 5,
                "june": 6,
                "july": 7,
                "august": 8,
                "september": 9,
                "october": 10,
                "november": 11,
                "december": 12,
            }
            month = months.get(month_name.lower())
            if month:
                return f"{year}-{month:02d}-{int(day):02d}"

        dutch_match = re.search(
            r"(?:maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag)?\s*(\d{1,2})\s+([a-z]+)\s+(\d{4})",
            text,
            flags=re.IGNORECASE,
        )
        if dutch_match:
            return dutch_match.group(0)
        return None

    def _parse_unix_timestamp(self, value: object) -> Optional[dt_date]:
        """Parse a UNIX timestamp into a date."""
        if value is None:
            return None
        try:
            if isinstance(value, str) and not value.strip().isdigit():
                return None
            return datetime.fromtimestamp(int(value)).date()
        except Exception:
            return None

    def _parse_dutch_date(self, value: Optional[str]) -> Optional[dt_date]:
        """Parse Dutch human-readable dates such as 'donderdag 21 mei 2026'."""
        if not value:
            return None
        months = {
            "januari": 1,
            "februari": 2,
            "maart": 3,
            "april": 4,
            "mei": 5,
            "juni": 6,
            "juli": 7,
            "augustus": 8,
            "september": 9,
            "oktober": 10,
            "november": 11,
            "december": 12,
        }
        lowered = re.sub(r"\s+", " ", value.strip().lower())
        match = re.search(
            r"(?:maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag)?\s*(\d{1,2})\s+([a-z]+)\s+(\d{4})",
            lowered,
        )
        if not match:
            return None
        day, month_name, year = match.groups()
        month = months.get(month_name)
        if month is None:
            return None
        try:
            return dt_date(int(year), month, int(day))
        except ValueError:
            return None

    def _find_nested_collections(self, payload: object) -> Iterable[list[dict[str, object]]]:
        """Yield nested lists of dictionaries from a JSON payload."""
        if isinstance(payload, list) and payload and all(isinstance(item, dict) for item in payload):
            yield payload
        if isinstance(payload, dict):
            for value in payload.values():
                for collection in self._find_nested_collections(value):
                    yield collection
        elif isinstance(payload, list):
            for item in payload:
                for collection in self._find_nested_collections(item):
                    yield collection

    def _parse_price(self, value: Optional[str]) -> Optional[float]:
        """Parse a numeric ticket price if available."""
        if not value:
            return None
        normalized = value.replace("EUR", "").replace("€", "").strip()
        normalized = re.sub(r"(?<=\d)\.(?=\d{3}\b)", "", normalized)
        normalized = normalized.replace(",", ".")
        match = re.search(r"(\d+(?:\.\d+)?)", normalized)
        return float(match.group(1)) if match else None

    def _extract_price_text(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract a likely price string from the page."""
        for selector in ("[itemprop='price']", ".price", "[data-testid='price']"):
            text = self._text(soup, selector)
            if text:
                return text
        return None

    def _extract_organizer_url(self, soup: BeautifulSoup) -> Optional[str]:
        """Extract an organizer/company URL when explicitly present."""
        aggregator_domains = {
            "festivalinfo.nl",
            "denhaag.com",
            "indebuurt.nl",
            "events.nl",
            "evenementen.nl",
            "eventbrite.nl",
            "eventbrite.com",
            "meetup.com",
            "rai.nl",
            "jaarbeurs.nl",
            "ahoy.nl",
            "brabanthallen.nl",
            "iamsterdam.com",
        }
        social_domains = {
            "linkedin.com",
            "facebook.com",
            "instagram.com",
            "x.com",
            "twitter.com",
            "youtube.com",
            "tiktok.com",
        }
        preferred_tokens = (
            "website",
            "naar website",
            "officiële website",
            "official website",
            "organisatie",
            "organisator",
            "company",
            "company website",
            "homepage",
            "visit website",
        )
        reject_tokens = (
            "ticket",
            "tickets",
            "reserve",
            "booking",
            "book now",
            "maps",
            "route",
            "share",
            "facebook",
            "instagram",
            "linkedin",
            "twitter",
            "x.com",
        )

        def _is_valid_external_url(url: Optional[str]) -> bool:
            if not url or not url.startswith("http"):
                return False
            lowered = url.lower()
            if any(token in lowered for token in reject_tokens):
                return False
            domain = lowered.split("//", 1)[-1].split("/", 1)[0].replace("www.", "")
            return domain not in aggregator_domains and domain not in social_domains

        ld_event = self._extract_json_ld_event(soup)
        organizer = self._ld_value(ld_event, "organizer")
        if isinstance(organizer, dict):
            organizer_url = organizer.get("url")
            if isinstance(organizer_url, str) and _is_valid_external_url(organizer_url):
                return organizer_url
        same_as = self._ld_value(ld_event, "sameAs")
        if isinstance(same_as, str) and _is_valid_external_url(same_as):
            return same_as
        if isinstance(same_as, list):
            for candidate in same_as:
                if isinstance(candidate, str) and _is_valid_external_url(candidate):
                    return candidate

        for selector in (
            "a[href*='organizer']",
            "a[href*='company']",
            "a[href*='website']",
            "a[href*='official']",
            "a[aria-label*='website' i]",
            "a[title*='website' i]",
            "a[aria-label*='organisator' i]",
            "a[title*='organisator' i]",
        ):
            node = soup.select_one(selector)
            href = node.get("href") if node else None
            if _is_valid_external_url(href):
                return href

        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not _is_valid_external_url(href):
                continue
            label_parts = [
                anchor.get_text(" ", strip=True),
                anchor.get("title", ""),
                anchor.get("aria-label", ""),
                " ".join(anchor.get("class", [])) if isinstance(anchor.get("class"), list) else "",
                anchor.get("data-testid", ""),
            ]
            text = " ".join(part for part in label_parts if part).lower()
            if any(token in text for token in preferred_tokens):
                return href
        return None

    def _estimate_attendance(self, description: Optional[str]) -> Optional[int]:
        """Estimate attendance from descriptive text if the page publishes a number."""
        if not description:
            return None
        lowered = description.lower()
        patterns = (
            r"(\d{1,3}(?:[.,]\d{3})?)\s+(?:bezoekers|visitors|attendees)",
            r"attendance[:\s]+(\d{1,3}(?:[.,]\d{3})?)",
        )
        for pattern in patterns:
            match = re.search(pattern, lowered)
            if match:
                normalized = match.group(1).replace(".", "").replace(",", "")
                return int(normalized)
        return None

    def _build_location(
        self,
        location_name: Optional[str],
        locality: Optional[str],
        country: Optional[str],
    ) -> Optional[str]:
        """Create a readable location string."""
        pieces = [part for part in [location_name, locality, country] if part]
        if not pieces:
            return None
        return ", ".join(dict.fromkeys(pieces))

    def _infer_event_type(self, name: Optional[str], description: Optional[str]) -> str:
        """Infer a business-friendly event type from visible text."""
        haystack = " ".join(part for part in [name or "", description or ""] if part).lower()
        mapping = {
            "festival": "festival",
            "food festival": "festival",
            "party": "festival",
            "club": "festival",
            "summit": "summit",
            "congress": "congress",
            "conferentie": "congress",
            "expo": "trade show",
            "beurs": "trade show",
            "product launch": "product launch",
            "meetup": "business event",
            "conference": "congress",
            "corporate": "corporate event",
            "award": "corporate event",
            "gala": "corporate event",
            "network": "business event",
            "investment": "business event",
            "open dag": "business event",
            "opening": "product launch",
        }
        for keyword, event_type in mapping.items():
            if keyword in haystack:
                return event_type
        return "business event"


class EventbriteSource(LiveHTMLSource):
    """Discover event listings from Eventbrite."""

    source_name = "eventbrite"
    listing_urls = _eventbrite_listing_urls()
    allowed_domains = ("eventbrite.com", "eventbrite.nl")
    link_selectors = ("a[href*='/e/']", "a.event-card-link")
    force_browser_for_listing = False

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Extract events directly from the Eventbrite listing JSON-LD."""
        self.last_fetch_errors = []
        events: list[DiscoveredEvent] = []
        listing_urls = self.listing_urls or _eventbrite_listing_urls()
        for listing_url in listing_urls:
            html = self._fetch_html(listing_url)
            if not html:
                continue
            soup = BeautifulSoup(html, "html.parser")
            for script in soup.select("script[type='application/ld+json']"):
                raw = script.get_text(strip=True)
                if not raw:
                    continue
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                if not isinstance(payload, dict):
                    continue
                for item in payload.get("itemListElement", []):
                    if not isinstance(item, dict):
                        continue
                    event = item.get("item")
                    if not isinstance(event, dict):
                        continue
                    start_date = self._parse_date(event.get("startDate"))
                    if not start_date:
                        continue
                    location = event.get("location") if isinstance(event.get("location"), dict) else {}
                    address = location.get("address") if isinstance(location.get("address"), dict) else {}
                    organizer = event.get("organizer") if isinstance(event.get("organizer"), dict) else {}
                    description = event.get("description") if isinstance(event.get("description"), str) else None
                    name = event.get("name") if isinstance(event.get("name"), str) else None
                    events.append(
                        DiscoveredEvent(
                            name=name or "",
                            date=start_date,
                            end_date=self._parse_date(event.get("endDate")) or start_date,
                            location=self._build_location(
                                location.get("name") if isinstance(location.get("name"), str) else None,
                                address.get("addressLocality") if isinstance(address.get("addressLocality"), str) else None,
                                address.get("addressCountry") if isinstance(address.get("addressCountry"), str) else None,
                            ),
                            organizer=organizer.get("name") if isinstance(organizer.get("name"), str) else None,
                            organizer_website=organizer.get("url") if isinstance(organizer.get("url"), str) else None,
                            source_url=event.get("url") if isinstance(event.get("url"), str) else None,
                            description=description,
                            attendance=self._estimate_attendance(description),
                            event_type=self._infer_event_type(name, description),
                            country=address.get("addressCountry") if isinstance(address.get("addressCountry"), str) else None,
                            city=address.get("addressLocality") if isinstance(address.get("addressLocality"), str) else None,
                            source_name=self.source_name,
                        )
                    )
        unique_events = self._deduplicate_events(events)
        self.logger.info(
            "events_found",
            extra={
                "source": self.source_name,
                "listing_count": len(listing_urls),
                "events_found": len(events),
                "events_deduplicated": len(events) - len(unique_events),
                "events_valid": len(unique_events),
            },
        )
        return unique_events

    def _deduplicate_events(self, events: list[DiscoveredEvent]) -> list[DiscoveredEvent]:
        """Remove obvious duplicates from Eventbrite listing data."""
        seen: set[tuple[str, Optional[dt_date], Optional[str]]] = set()
        unique_events: list[DiscoveredEvent] = []
        for event in events:
            key = (event.name.strip().lower(), event.date, (event.location or "").strip().lower())
            if not event.name or key in seen:
                continue
            seen.add(key)
            unique_events.append(event)
        return unique_events


class MeetupSource(LiveHTMLSource):
    """Discover event listings from Meetup."""

    source_name = "meetup"
    listing_urls = _meetup_listing_urls()
    allowed_domains = ("meetup.com",)
    link_selectors = ("a[href*='/events/']", "a[data-event-label]")
    force_browser_for_listing = True
    force_browser_for_detail = False

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Extract events directly from Meetup JSON-LD on the listing page."""
        self.last_fetch_errors = []
        events: list[DiscoveredEvent] = []
        listing_urls = self.listing_urls or _meetup_listing_urls()
        for listing_url in listing_urls:
            html = self._fetch_html(listing_url)
            if not html:
                continue
            soup = BeautifulSoup(html, "html.parser")
            for script in soup.select("script[type='application/ld+json']"):
                raw = script.get_text(strip=True)
                if not raw:
                    continue
                try:
                    payload = json.loads(raw)
                except json.JSONDecodeError:
                    continue
                entries = payload if isinstance(payload, list) else [payload]
                for entry in entries:
                    if not isinstance(entry, dict) or not self._is_event_type(entry.get("@type")):
                        continue
                    start_date = self._parse_date(entry.get("startDate"))
                    if not start_date:
                        continue
                    location = entry.get("location") if isinstance(entry.get("location"), dict) else {}
                    address = location.get("address") if isinstance(location.get("address"), dict) else {}
                    organizer = entry.get("organizer") if isinstance(entry.get("organizer"), dict) else {}
                    description = entry.get("description") if isinstance(entry.get("description"), str) else None
                    name = entry.get("name") if isinstance(entry.get("name"), str) else None
                    events.append(
                        DiscoveredEvent(
                            name=name or "",
                            date=start_date,
                            end_date=self._parse_date(entry.get("endDate")) or start_date,
                            location=self._build_location(
                                location.get("name") if isinstance(location.get("name"), str) else None,
                                address.get("addressLocality") if isinstance(address.get("addressLocality"), str) else None,
                                address.get("addressCountry") if isinstance(address.get("addressCountry"), str) else None,
                            ),
                            organizer=organizer.get("name") if isinstance(organizer.get("name"), str) else None,
                            organizer_website=organizer.get("url") if isinstance(organizer.get("url"), str) else None,
                            source_url=entry.get("url") if isinstance(entry.get("url"), str) else None,
                            description=description,
                            attendance=self._estimate_attendance(description),
                            event_type=self._infer_event_type(name, description),
                            country=address.get("addressCountry") if isinstance(address.get("addressCountry"), str) else None,
                            city=address.get("addressLocality") if isinstance(address.get("addressLocality"), str) else None,
                            source_name=self.source_name,
                        )
                    )
        unique_events = self._deduplicate_events(events)
        self.logger.info(
            "events_found",
            extra={
                "source": self.source_name,
                "listing_count": len(listing_urls),
                "events_found": len(events),
                "events_deduplicated": len(events) - len(unique_events),
                "events_valid": len(unique_events),
            },
        )
        return unique_events

    def _deduplicate_events(self, events: list[DiscoveredEvent]) -> list[DiscoveredEvent]:
        """Remove obvious duplicates from Meetup listing data."""
        seen: set[tuple[str, Optional[dt_date], Optional[str]]] = set()
        unique_events: list[DiscoveredEvent] = []
        for event in events:
            key = (event.name.strip().lower(), event.date, (event.location or "").strip().lower())
            if not event.name or key in seen:
                continue
            seen.add(key)
            unique_events.append(event)
        return unique_events


class FestivalInfoSource(LiveHTMLSource):
    """Discover events from Festivalinfo.nl."""

    source_name = "festivalinfo"
    listing_urls = tuple(
        ["https://festivalinfo.nl/festivals/"]
        + [f"https://festivalinfo.nl/festivals/?page={page}" for page in range(2, 41)]
    )
    allowed_domains = ("festivalinfo.nl",)
    link_selectors = ("a[href*='/festival/']", "a[href*='/event/']")
    max_detail_urls = 80

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Parse Festivalinfo listing rows directly to avoid aggressive detail crawling."""
        self.last_fetch_errors = []
        events: list[DiscoveredEvent] = []
        for listing_url in self.listing_urls:
            html = self._fetch_html(listing_url)
            if not html:
                continue
            events.extend(self._extract_events_from_listing(listing_url, html))

        unique_events = self._deduplicate_events(events)
        self.logger.info(
            "events_found",
            extra={
                "source": self.source_name,
                "listing_count": len(self.listing_urls),
                "events_found": len(events),
                "events_deduplicated": len(events) - len(unique_events),
                "events_valid": len(unique_events),
            },
        )
        return unique_events

    def _extract_events_from_listing(self, listing_url: str, html: str) -> list[DiscoveredEvent]:
        """Extract Festivalinfo events directly from agenda rows on the listing page."""
        soup = BeautifulSoup(html, "html.parser")
        events: list[DiscoveredEvent] = []
        for row in soup.select("section.twelvecol.overflow.relative"):
            anchor = row.select_one("a[href*='/festival/']")
            date_container = row.select_one(".festival_agenda_date")
            if not anchor or not date_container:
                continue
            href = anchor.get("href")
            if not href:
                continue
            detail_url = urljoin(listing_url, href)
            year_match = re.search(r"/(20\d{2})/?$", detail_url)
            year = int(year_match.group(1)) if year_match else None
            start_date = self._parse_short_dutch_date(date_container.get_text(" ", strip=True), year)
            if not start_date:
                continue

            name = self._text(anchor, "strong")
            location_text = self._text(anchor, ".td_2")
            if not name or not location_text:
                continue
            city, country = self._parse_listing_location(location_text)
            events.append(
                DiscoveredEvent(
                    name=name.strip(),
                    date=start_date,
                    end_date=start_date,
                    location=self._build_location(city, city, country),
                    organizer=None,
                    organizer_website=None,
                    source_url=detail_url,
                    description=None,
                    attendance=None,
                    event_type=self._infer_event_type(name, None),
                    country=country,
                    city=city,
                    source_name=self.source_name,
                )
            )
        return events

    def _extract_listing_urls(self, listing_url: str, html: str) -> list[str]:
        """Extract only real festival detail pages from Festivalinfo."""
        soup = BeautifulSoup(html, "html.parser")
        urls: list[str] = []
        for anchor in soup.select("a[href*='/festival/']"):
            href = anchor.get("href")
            if not href or "/submit/" in href or "/login" in href:
                continue
            absolute = urljoin(listing_url, href)
            if re.search(r"/festival/\d+/.+/\d{4}/", absolute):
                urls.append(absolute)
        return urls

    def _parse_listing_location(self, value: str) -> tuple[Optional[str], Optional[str]]:
        """Parse a Festivalinfo listing location block like 'Arnhem, Nederland'."""
        parts = [part.strip() for part in re.split(r",|\n", value) if part.strip()]
        if not parts:
            return None, None
        city = parts[0]
        country = parts[1] if len(parts) > 1 else None
        return city, country

    def _extract_event_from_detail(self, detail_url: str) -> Optional[DiscoveredEvent]:
        """Extract Festivalinfo events from detail pages with Dutch short dates."""
        html = self._fetch_html(detail_url)
        if not html:
            return None

        soup = BeautifulSoup(html, "html.parser")
        ld_event = self._extract_json_ld_event(soup)
        name = self._pick_text(
            self._ld_value(ld_event, "name"),
            self._text(soup, "h1"),
            self._meta_content(soup, "og:title"),
        )
        text = soup.get_text("\n", strip=True)
        year_match = re.search(r"/(20\d{2})/?$", detail_url)
        year = int(year_match.group(1)) if year_match else None
        start_date = self._parse_short_dutch_date(text, year)
        if not name or not start_date:
            return None

        location_match = re.search(r"([A-Za-zÀ-ÿ'’ .-]+),\s*(Nederland|België|Belgie|Luxemburg|Luxembourg)", text)
        city = location_match.group(1).strip() if location_match else None
        country = location_match.group(2).strip() if location_match else None
        description = self._pick_text(
            self._ld_value(ld_event, "description"),
            self._meta_content(soup, "description"),
        )
        event = DiscoveredEvent(
            name=name.strip(),
            date=start_date,
            end_date=start_date,
            location=self._build_location(city, city, country),
            organizer=None,
            organizer_website=None,
            source_url=detail_url,
            description=description,
            attendance=self._estimate_attendance(description),
            event_type=self._infer_event_type(name, description),
            country=country,
            city=city,
            source_name=self.source_name,
        )
        event.organizer_website = self._extract_festivalinfo_organizer_url(soup, detail_url)
        if not event.organizer_website:
            event.organizer_website = EvenementenNLOpenAgendaSource()._search_official_website(
                name=event.name,
                city=event.city,
                detail_url=detail_url,
            )
        return event

    def _extract_festivalinfo_organizer_url(self, soup: BeautifulSoup, detail_url: str) -> Optional[str]:
        """Extract the most likely official festival or organizer website from a Festivalinfo detail page."""
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute = urljoin(detail_url, href)
            lowered = absolute.lower()
            if any(
                token in lowered
                for token in (
                    "festivalinfo.nl",
                    "facebook.com",
                    "instagram.com",
                    "linkedin.com",
                    "twitter.com",
                    "x.com",
                    "youtube.com",
                    "tiktok.com",
                    "spotify.com",
                )
            ):
                continue
            label = " ".join(
                [
                    href,
                    anchor.get_text(" ", strip=True),
                    anchor.get("title", "") or "",
                    anchor.get("aria-label", "") or "",
                    " ".join(anchor.get("class", [])) if isinstance(anchor.get("class"), list) else "",
                ]
            ).lower()
            if any(
                token in label
                for token in (
                    "website",
                    "site",
                    "offici",
                    "festival website",
                    "festivalsite",
                    "homepage",
                    "bezoek website",
                    "website festival",
                )
            ):
                return absolute
        return None

    def _parse_short_dutch_date(self, text: str, year: Optional[int]) -> Optional[dt_date]:
        """Parse short Dutch formats like 'vr 12 jun' and combine with the known year."""
        if year is None:
            return None
        months = {
            "jan": 1,
            "feb": 2,
            "mrt": 3,
            "apr": 4,
            "mei": 5,
            "jun": 6,
            "jul": 7,
            "aug": 8,
            "sep": 9,
            "okt": 10,
            "nov": 11,
            "dec": 12,
        }
        match = re.search(r"\b(?:ma|di|wo|do|vr|za|zo)\s+(\d{1,2})\s+([a-z]{3})\b", text.lower())
        if not match:
            return None
        day, month_name = match.groups()
        month = months.get(month_name)
        if month is None:
            return None
        try:
            return dt_date(year, month, int(day))
        except ValueError:
            return None

    def _deduplicate_events(self, events: list[DiscoveredEvent]) -> list[DiscoveredEvent]:
        """Remove duplicate Festivalinfo entries coming from multiple listing pages."""
        seen: set[tuple[str, Optional[dt_date], Optional[str]]] = set()
        unique_events: list[DiscoveredEvent] = []
        for event in events:
            key = (event.name.strip().lower(), event.date, (event.location or "").strip().lower())
            if not event.name or key in seen:
                continue
            seen.add(key)
            unique_events.append(event)
        return unique_events


class EventsNLSource(LiveHTMLSource):
    """Discover events from Events.nl."""

    source_name = "events_nl"
    listing_urls = ("https://www.events.nl/evenementenkalender",)
    allowed_domains = ("events.nl",)
    link_selectors = ("a[href*='/evenementenkalender/']", "a[href*='/kalender/']")
    max_detail_urls = 40

    def _extract_listing_urls(self, listing_url: str, html: str) -> list[str]:
        """Extract only real event detail pages from Events.nl."""
        soup = BeautifulSoup(html, "html.parser")
        urls: list[str] = []
        for anchor in soup.select("a[href]"):
            href = anchor.get("href")
            if not href:
                continue
            absolute = urljoin(listing_url, href)
            if re.search(r"/(evenementenkalender|kalender)/[a-z0-9-]+/?$", absolute):
                urls.append(absolute)
        return urls

    def _extract_event_from_detail(self, detail_url: str) -> Optional[DiscoveredEvent]:
        """Extract Events.nl event details from visible page blocks."""
        html = self._fetch_html(detail_url)
        if not html:
            return None

        soup = BeautifulSoup(html, "html.parser")
        ld_event = self._extract_json_ld_event(soup)
        name = self._pick_text(self._ld_value(ld_event, "name"), self._text(soup, "h1"), self._meta_content(soup, "og:title"))
        if not name:
            return None

        lines = [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]
        location_line = None
        date_line = None
        event_type = None
        ignored_lines = {
            "Home",
            "Evenementenkalender",
            "Nieuws",
            "Locaties",
            "Leveranciers",
            "Freelancers",
            "Inspiratie",
            "Eventjobs",
            "Over ons",
            "Contact",
            "Inloggen",
            "Zoeken",
            "Menu",
            "Link",
            "Kopieer link naar event",
            "Link gekopieerd",
        }
        type_candidates = {"Congres", "Festival", "Event", "Beurs", "Branche-event"}
        for index, line in enumerate(lines):
            if line == name:
                for back in range(max(0, index - 3), index):
                    candidate = lines[back]
                    if candidate in type_candidates:
                        event_type = candidate.lower()
                for forward in range(index + 1, min(len(lines), index + 6)):
                    candidate = lines[forward]
                    if candidate in ignored_lines:
                        continue
                    if date_line is None and re.search(r"\d{1,2}\s+(?:t/m\s+\d{1,2}\s+)?[a-z]+\s+\d{4}", candidate.lower()):
                        date_line = candidate
                        continue
                    if location_line is None and (
                        " - " in candidate or ", " in candidate
                    ):
                        location_line = candidate
                        continue
                break

        start_date, end_date = self._parse_events_nl_date_range(date_line)
        if start_date is None:
            start_date = self._parse_date(self._ld_value(ld_event, "startDate"))
        if start_date is None:
            return None
        if end_date is None:
            end_date = self._parse_date(self._ld_value(ld_event, "endDate")) or start_date

        city, location_name = self._parse_events_nl_location(location_line)
        description = self._pick_text(self._meta_content(soup, "description"), self._ld_value(ld_event, "description"))
        organizer_website = self._extract_organizer_url(soup)
        country = "Nederland" if city else None
        return DiscoveredEvent(
            name=name.strip(),
            date=start_date,
            end_date=end_date,
            location=self._build_location(location_name, city, country),
            organizer=None,
            organizer_website=organizer_website,
            source_url=detail_url,
            description=description,
            attendance=self._estimate_attendance(description),
            event_type=self._infer_event_type(event_type or name, description),
            country=country,
            city=city,
            source_name=self.source_name,
        )

    def _parse_events_nl_location(self, location_line: Optional[str]) -> tuple[Optional[str], Optional[str]]:
        """Parse visible Events.nl locations like 'Den Haag - Grote Kerk'."""
        if not location_line:
            return None, None
        parts = [part.strip() for part in re.split(r"\s+-\s+", location_line, maxsplit=1) if part.strip()]
        if len(parts) == 2:
            left_part, right_part = parts
            postal_chunks = [part.strip() for part in left_part.split(",") if part.strip()]
            postal_index = next(
                (
                    index
                    for index, chunk in enumerate(postal_chunks)
                    if re.search(r"\b\d{4}\s?[A-Z]{2}\b", chunk, flags=re.IGNORECASE)
                ),
                None,
            )
            if postal_index is not None and postal_index + 1 < len(postal_chunks):
                return postal_chunks[postal_index + 1], right_part
            return left_part, right_part
        if "," in location_line:
            chunks = [part.strip() for part in location_line.split(",") if part.strip()]
            postal_index = next(
                (
                    index
                    for index, chunk in enumerate(chunks)
                    if re.search(r"\b\d{4}\s?[A-Z]{2}\b", chunk, flags=re.IGNORECASE)
                ),
                None,
            )
            if postal_index is not None and postal_index + 1 < len(chunks):
                return chunks[postal_index + 1], location_line
            return chunks[0], location_line
        return location_line.strip(), None

    def _parse_events_nl_date_range(self, value: Optional[str]) -> tuple[Optional[dt_date], Optional[dt_date]]:
        """Parse visible Events.nl date lines like '19 t/m 21 juni 2026'."""
        if not value:
            return None, None
        months = {
            "januari": 1,
            "februari": 2,
            "maart": 3,
            "april": 4,
            "mei": 5,
            "juni": 6,
            "juli": 7,
            "augustus": 8,
            "september": 9,
            "oktober": 10,
            "november": 11,
            "december": 12,
        }
        lowered = value.lower()
        range_match = re.search(r"(\d{1,2})\s+t/m\s+(\d{1,2})\s+([a-z]+)\s+(\d{4})", lowered)
        if range_match:
            start_day, end_day, month_name, year = range_match.groups()
            month = months.get(month_name)
            if month:
                return dt_date(int(year), month, int(start_day)), dt_date(int(year), month, int(end_day))
        single_match = re.search(r"(\d{1,2})\s+([a-z]+)\s+(\d{4})", lowered)
        if single_match:
            day, month_name, year = single_match.groups()
            month = months.get(month_name)
            if month:
                single_date = dt_date(int(year), month, int(day))
                return single_date, single_date
        return None, None


class EvenementenNLOpenAgendaSource(LiveHTMLSource):
    """Discover events from evenementen.nl search result pages."""

    source_name = "evenementen_nl"
    listing_urls = _evenementen_nl_listing_urls()
    allowed_domains = ("evenementen.nl",)
    link_selectors = ("a[href*='/events/']",)
    max_detail_urls = 1200
    search_attempts = 3

    def _extract_listing_urls(self, listing_url: str, html: str) -> list[str]:
        """Extract only concrete event detail links from evenementen.nl results."""
        soup = BeautifulSoup(html, "html.parser")
        urls: list[str] = []
        for anchor in soup.select("a[href]"):
            href = anchor.get("href")
            if not href:
                continue
            absolute = urljoin(listing_url, href)
            if re.search(r"https://(?:www\.)?evenementen\.nl/events/[a-z0-9-]+/?$", absolute):
                urls.append(absolute)
        return urls

    def _extract_event_from_detail(self, detail_url: str) -> Optional[DiscoveredEvent]:
        """Extract a concrete event and resolve the official site when needed."""
        event = super()._extract_event_from_detail(detail_url)
        if not event:
            return None
        if not event.organizer_website:
            event.organizer_website = self._search_official_website(
                name=event.name,
                city=event.city,
                detail_url=detail_url,
            )
        return event

    def _search_official_website(self, *, name: str, city: str | None, detail_url: str) -> str | None:
        """Search for the official website when evenementen.nl does not expose it directly."""
        cache = getattr(self, "_search_cache", None)
        if cache is None:
            cache = {}
            self._search_cache = cache
        cache_key = f"{name.lower()}::{(city or '').lower()}"
        if cache_key in cache:
            return cache[cache_key]

        query_variants = self._official_website_queries(name=name, city=city)
        search_urls = ("https://html.duckduckgo.com/html/", "https://duckduckgo.com/html/")
        for query in query_variants[: self.search_attempts * 2]:
            for search_url in search_urls:
                try:
                    response = requests.get(
                        search_url,
                        params={"q": query},
                        timeout=12,
                        headers={
                            "User-Agent": (
                                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36"
                            ),
                            "Accept-Language": "nl-NL,nl;q=0.9,en;q=0.8",
                        },
                    )
                    response.raise_for_status()
                except Exception:
                    continue
                website = self._extract_search_result_website(
                    response.text,
                    detail_url=detail_url,
                    name=name,
                    city=city,
                )
                if website:
                    cache[cache_key] = website
                    return website

        cache[cache_key] = None
        return None

    def _official_website_queries(self, *, name: str, city: str | None) -> tuple[str, ...]:
        """Build a few explicit search variants for official event or organizer sites."""
        base_parts = [name]
        if city:
            base_parts.append(city)
        base = " ".join(part for part in base_parts if part).strip()
        return (
            f"{base} officiële website",
            f"{base} event officiële website",
            f"{base} festival officiële website",
            f"{base} organisatie officiële website",
            f"{base} tickets officiële website",
            f"{base} locatie officiële website",
        )

    def _extract_search_result_website(
        self,
        html: str,
        *,
        detail_url: str,
        name: str,
        city: str | None,
    ) -> str | None:
        """Extract the best plausible official website from a search result page."""
        soup = BeautifulSoup(html, "html.parser")
        best_candidate: tuple[int, str] | None = None
        brand_tokens = [token.lower() for token in re.findall(r"[a-zA-Z0-9À-ÖØ-öø-ÿ]{3,}", name)]
        city_token = (city or "").strip().lower()
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            candidate = self._normalize_search_result_url(href, base_url=detail_url)
            if not candidate or not self._is_external_business_url(candidate):
                continue
            score = self._official_candidate_score(candidate, brand_tokens=brand_tokens, city=city_token)
            if best_candidate is None or score > best_candidate[0]:
                best_candidate = (score, candidate)
        return best_candidate[1] if best_candidate and best_candidate[0] > 0 else None

    def _official_candidate_score(self, url: str, *, brand_tokens: list[str], city: str) -> int:
        """Prefer candidate domains and paths that resemble the event or organizer brand."""
        lowered = url.lower()
        domain = re.sub(r"^www\.", "", urlparse(url).netloc.lower())
        score = 0
        for token in brand_tokens[:4]:
            if token in domain:
                score += 4
            if token in lowered:
                score += 1
        if city and city in lowered:
            score += 1
        if any(token in lowered for token in ("festival", "event", "events", "congres", "conference", "summit", "expo")):
            score += 2
        if any(token in lowered for token in ("tickets", "agenda", "programma", "line-up")):
            score -= 1
        return score

    def _normalize_search_result_url(self, href: str, *, base_url: str) -> str | None:
        """Normalize direct and redirect-style search result URLs."""
        absolute_url = urljoin(base_url, href)
        parsed = urlparse(absolute_url)
        if parsed.netloc.endswith("duckduckgo.com"):
            query_match = re.search(r"[?&]uddg=([^&]+)", absolute_url)
            if query_match:
                decoded = requests.utils.unquote(query_match.group(1))
                return self._normalize_external_url(decoded, base_url)
        return self._normalize_external_url(absolute_url, base_url)

    def _normalize_external_url(self, url: str, base_url: str) -> str | None:
        """Normalize and validate a possible external business URL."""
        if not url:
            return None
        absolute = urljoin(base_url, url).strip()
        if not absolute.startswith("http"):
            return None
        return absolute

    def _is_external_business_url(self, url: str) -> bool:
        """Keep only plausible external business URLs, not aggregators or socials."""
        lowered = url.lower()
        if any(
            token in lowered
            for token in (
                "evenementen.nl",
                "festivalinfo.nl",
                "events.nl",
                "eventbrite.",
                "meetup.com",
                "facebook.com",
                "instagram.com",
                "linkedin.com",
                "twitter.com",
                "x.com",
                "youtube.com",
                "tiktok.com",
            )
        ):
            return False
        return True

    def _parse_events_nl_location(self, location_line: Optional[str]) -> tuple[Optional[str], Optional[str]]:
        """Parse visible Events.nl locations like 'Den Haag - Grote Kerk'."""
        if not location_line:
            return None, None
        parts = [part.strip() for part in re.split(r"\s+-\s+", location_line, maxsplit=1) if part.strip()]
        if len(parts) == 2:
            left_part, right_part = parts
            postal_chunks = [part.strip() for part in left_part.split(",") if part.strip()]
            postal_index = next(
                (
                    index
                    for index, chunk in enumerate(postal_chunks)
                    if re.search(r"\b\d{4}\s?[A-Z]{2}\b", chunk, flags=re.IGNORECASE)
                ),
                None,
            )
            if postal_index is not None and postal_index + 1 < len(postal_chunks):
                return postal_chunks[postal_index + 1], right_part
            return left_part, right_part
        if "," in location_line:
            chunks = [part.strip() for part in location_line.split(",") if part.strip()]
            postal_index = next(
                (
                    index
                    for index, chunk in enumerate(chunks)
                    if re.search(r"\b\d{4}\s?[A-Z]{2}\b", chunk, flags=re.IGNORECASE)
                ),
                None,
            )
            if postal_index is not None and postal_index + 1 < len(chunks):
                return chunks[postal_index + 1], location_line
            return chunks[0], location_line
        return location_line.strip(), None

    def _parse_events_nl_date_range(self, value: Optional[str]) -> tuple[Optional[dt_date], Optional[dt_date]]:
        """Parse visible Events.nl date lines like '19 t/m 21 juni 2026'."""
        if not value:
            return None, None
        months = {
            "januari": 1,
            "februari": 2,
            "maart": 3,
            "april": 4,
            "mei": 5,
            "juni": 6,
            "juli": 7,
            "augustus": 8,
            "september": 9,
            "oktober": 10,
            "november": 11,
            "december": 12,
        }
        lowered = value.lower()
        range_match = re.search(r"(\d{1,2})\s+t/m\s+(\d{1,2})\s+([a-z]+)\s+(\d{4})", lowered)
        if range_match:
            start_day, end_day, month_name, year = range_match.groups()
            month = months.get(month_name)
            if month:
                return dt_date(int(year), month, int(start_day)), dt_date(int(year), month, int(end_day))
        single_match = re.search(r"(\d{1,2})\s+([a-z]+)\s+(\d{4})", lowered)
        if single_match:
            day, month_name, year = single_match.groups()
            month = months.get(month_name)
            if month:
                single_date = dt_date(int(year), month, int(day))
                return single_date, single_date
        return None, None


class JaarbeursSource(LiveHTMLSource):
    """Discover events from Jaarbeurs."""

    source_name = "jaarbeurs"
    listing_urls = ("https://www.jaarbeurs.nl/agenda/",)
    allowed_domains = ("jaarbeurs.nl",)
    link_selectors = ("a[href*='/agenda/']", "a[href*='/event/']")

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Extract agenda cards directly from the Jaarbeurs listing page."""
        self.last_fetch_errors = []
        events: list[DiscoveredEvent] = []
        for listing_url in self.listing_urls:
            html = self._fetch_html(listing_url)
            if not html:
                continue

            soup = BeautifulSoup(html, "html.parser")
            for card in soup.select("a.agenda-overview-item"):
                href = card.get("href")
                title = self._text(card, "h4")
                if not href or not title:
                    continue

                date_text = None
                for span in card.select("span"):
                    candidate = span.get_text(" ", strip=True)
                    if candidate and re.search(r"\d{4}", candidate):
                        date_text = candidate
                        break

                start_date = self._parse_dutch_date(date_text)
                summary = self._pick_text(
                    self._text(card, ".agenda-overview-item__content p"),
                    self._text(card, "p"),
                    card.get("data-content"),
                )
                absolute_url = urljoin(listing_url, href)
                events.append(
                    DiscoveredEvent(
                        name=title,
                        date=start_date,
                        end_date=start_date,
                        location="Jaarbeurs Utrecht, Nederland",
                        organizer="Jaarbeurs",
                        organizer_website="https://www.jaarbeurs.nl",
                        source_url=absolute_url,
                        description=summary,
                        attendance=self._estimate_attendance(summary),
                        event_type=self._infer_event_type(title, summary),
                        country="Nederland",
                        city="Utrecht",
                        source_name=self.source_name,
                    )
                )

        unique_events = self._deduplicate_events(events)
        self.logger.info(
            "events_found",
            extra={
                "source": self.source_name,
                "events_found": len(events),
                "events_deduplicated": len(events) - len(unique_events),
                "events_valid": len(unique_events),
            },
        )
        return unique_events

    def _text(self, soup_or_node: BeautifulSoup, selector: str) -> Optional[str]:
        """Read stripped text from a CSS selector."""
        node = soup_or_node.select_one(selector)
        return node.get_text(" ", strip=True) if node else None

    def _deduplicate_events(self, events: list[DiscoveredEvent]) -> list[DiscoveredEvent]:
        """Remove obvious duplicates from a source-specific event list."""
        seen: set[tuple[str, Optional[dt_date], Optional[str]]] = set()
        unique_events: list[DiscoveredEvent] = []
        for event in events:
            key = (event.name.strip().lower(), event.date, (event.location or "").strip().lower())
            if key in seen:
                continue
            seen.add(key)
            unique_events.append(event)
        return unique_events


class RAIAmsterdamSource(LiveHTMLSource):
    """Discover events from RAI Amsterdam."""

    source_name = "rai_amsterdam"
    listing_urls = ("https://www.rai.nl/en/calendar/",)
    allowed_domains = ("rai.nl",)
    link_selectors = ("a[href*='/agenda/']", "a[href*='/events/']", "a[href*='/event/']")

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Extract agenda items from the RAI Next.js listing payload."""
        self.last_fetch_errors = []
        events: list[DiscoveredEvent] = []
        for listing_url in self.listing_urls:
            html = self._fetch_html(listing_url)
            if not html:
                continue

            soup = BeautifulSoup(html, "html.parser")
            script = soup.select_one("script#__NEXT_DATA__")
            if not script:
                self.logger.info("source_parse_failed", extra={"source": self.source_name, "reason": "missing_next_data"})
                continue

            raw_payload = script.get_text(strip=True)
            try:
                payload = json.loads(raw_payload)
            except json.JSONDecodeError as exc:
                self.logger.info(
                    "source_parse_failed",
                    extra={"source": self.source_name, "reason": "invalid_next_data", "error": str(exc)},
                )
                continue

            for collection in self._find_nested_collections(payload):
                for item in collection:
                    title = item.get("title")
                    start_date = self._parse_unix_timestamp(item.get("start_date"))
                    if not isinstance(title, str) or start_date is None:
                        continue
                    seo_path = item.get("seo_friendly_url")
                    description = item.get("description") if isinstance(item.get("description"), str) else None
                    subtitle = item.get("subtitle") if isinstance(item.get("subtitle"), str) else None
                    organizer = item.get("organiser") if isinstance(item.get("organiser"), str) else None
                    raw_location = item.get("location") if isinstance(item.get("location"), str) else None
                    location = self._build_location(raw_location, "Amsterdam", "Nederland")
                    source_url = None
                    if isinstance(seo_path, str) and seo_path.strip():
                        source_url = urljoin(listing_url, seo_path)
                    elif isinstance(item.get("website_url"), str):
                        source_url = item.get("website_url")
                    events.append(
                        DiscoveredEvent(
                            name=title.strip(),
                            date=start_date,
                            end_date=self._parse_unix_timestamp(item.get("end_date")) or start_date,
                            location=location or "RAI Amsterdam, Nederland",
                            organizer=organizer,
                            organizer_website=item.get("website_url") if isinstance(item.get("website_url"), str) else None,
                            source_url=source_url,
                            description=self._pick_text(subtitle, description),
                            attendance=self._estimate_attendance(description),
                            event_type=self._infer_event_type(title, self._pick_text(subtitle, description)),
                            country="Nederland",
                            city="Amsterdam",
                            source_name=self.source_name,
                        )
                    )

        unique_events = self._deduplicate_events(events)
        self.logger.info(
            "events_found",
            extra={
                "source": self.source_name,
                "events_found": len(events),
                "events_deduplicated": len(events) - len(unique_events),
                "events_valid": len(unique_events),
            },
        )
        return unique_events

    def _deduplicate_events(self, events: list[DiscoveredEvent]) -> list[DiscoveredEvent]:
        """Remove obvious duplicates from the extracted RAI payload."""
        seen: set[tuple[str, Optional[dt_date], Optional[str]]] = set()
        unique_events: list[DiscoveredEvent] = []
        for event in events:
            key = (event.name.strip().lower(), event.date, (event.location or "").strip().lower())
            if key in seen:
                continue
            seen.add(key)
            unique_events.append(event)
        return unique_events


class AhoySource(LiveHTMLSource):
    """Discover events from Rotterdam Ahoy agenda pages."""

    source_name = "rotterdam_ahoy"
    listing_urls = (
        "https://www.ahoy.nl/agenda",
        "https://www.ahoy.nl/agenda/festival",
        "https://www.ahoy.nl/agenda/vakbeurs",
        "https://www.ahoy.nl/agenda/show/",
    )
    allowed_domains = ("ahoy.nl",)
    link_selectors = ("a[href*='/events/']", "a[href*='/agenda/']")
    max_detail_urls = 40

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Extract agenda items directly from visible Ahoy listing content."""
        self.last_fetch_errors = []
        events: list[DiscoveredEvent] = []
        for listing_url in self.listing_urls:
            html = self._fetch_html(listing_url)
            if not html:
                continue
            events.extend(self._extract_events_from_listing(listing_url, html))

        unique_events = self._deduplicate_events(events)
        self.logger.info(
            "events_found",
            extra={
                "source": self.source_name,
                "listing_count": len(self.listing_urls),
                "events_found": len(events),
                "events_deduplicated": len(events) - len(unique_events),
                "events_valid": len(unique_events),
            },
        )
        return unique_events

    def _extract_events_from_listing(self, listing_url: str, html: str) -> list[DiscoveredEvent]:
        """Extract Ahoy events from links and surrounding visible text."""
        soup = BeautifulSoup(html, "html.parser")
        events: list[DiscoveredEvent] = []
        for anchor in soup.select("a[href]"):
            href = anchor.get("href")
            if not href:
                continue
            absolute_url = urljoin(listing_url, href)
            if not re.search(r"/(events|agenda)/[a-z0-9-]+/?$", absolute_url):
                continue
            name = anchor.get_text(" ", strip=True)
            if not name or len(name) < 4:
                continue

            container = anchor.parent
            if container is None:
                continue
            context_text = container.get_text(" ", strip=True)
            start_date = self._parse_ahoy_date(context_text)
            if not start_date:
                continue
            event_type = self._extract_ahoy_type(context_text)
            if event_type is None:
                event_type = self._infer_event_type(name, context_text)
            description = context_text if context_text and context_text != name else None
            events.append(
                DiscoveredEvent(
                    name=name,
                    date=start_date,
                    end_date=start_date,
                    location="Rotterdam Ahoy, Rotterdam, Nederland",
                    organizer="Rotterdam Ahoy",
                    organizer_website="https://www.ahoy.nl",
                    source_url=absolute_url,
                    description=description,
                    attendance=self._estimate_attendance(description),
                    event_type=event_type,
                    country="Nederland",
                    city="Rotterdam",
                    source_name=self.source_name,
                )
            )
        return events

    def _parse_ahoy_date(self, text: str) -> Optional[dt_date]:
        """Parse Dutch Ahoy listing dates like 'Woensdag18.03' or '18 maart 2026'."""
        lowered = re.sub(r"\s+", " ", text.lower())
        explicit = re.search(r"(\d{1,2})\s+([a-z]+)\s+(20\d{2})", lowered)
        if explicit:
            return self._parse_dutch_date(explicit.group(0))
        short = re.search(
            r"(maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag)?\s*(\d{1,2})\.(\d{2})",
            lowered,
        )
        if not short:
            return None
        _weekday, day, month = short.groups()
        year = datetime.now().year
        try:
            parsed = dt_date(year, int(month), int(day))
        except ValueError:
            return None
        if parsed < dt_date.today().replace(month=1, day=1):
            return None
        return parsed

    def _extract_ahoy_type(self, text: str) -> Optional[str]:
        """Infer Ahoy-specific event types from visible labels."""
        lowered = text.lower()
        mapping = {
            "festival": "festival",
            "vakbeurs": "trade show",
            "publieksbeurs": "trade show",
            "zakelijke bijeenkomst": "business event",
            "concert": "festival",
            "sport": "business event",
            "show": "festival",
        }
        for keyword, event_type in mapping.items():
            if keyword in lowered:
                return event_type
        return None

    def _deduplicate_events(self, events: list[DiscoveredEvent]) -> list[DiscoveredEvent]:
        """Remove obvious duplicates from Ahoy listing data."""
        seen: set[tuple[str, Optional[dt_date], Optional[str]]] = set()
        unique_events: list[DiscoveredEvent] = []
        for event in events:
            key = (event.name.strip().lower(), event.date, (event.location or "").strip().lower())
            if not event.name or key in seen:
                continue
            seen.add(key)
            unique_events.append(event)
        return unique_events


class BrabanthallenSource(LiveHTMLSource):
    """Discover events from the Brabanthallen agenda."""

    source_name = "brabanthallen"
    listing_urls = ("https://www.brabanthallen.nl/agenda/", "https://www.brabanthallen.nl/")
    allowed_domains = ("brabanthallen.nl",)
    link_selectors = ("a[href*='/agenda/']",)
    max_detail_urls = 50

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Extract Brabanthallen agenda items from listing pages."""
        self.last_fetch_errors = []
        events: list[DiscoveredEvent] = []
        for listing_url in self.listing_urls:
            html = self._fetch_html(listing_url)
            if not html:
                continue
            events.extend(self._extract_events_from_listing(listing_url, html))

        unique_events = self._deduplicate_events(events)
        self.logger.info(
            "events_found",
            extra={
                "source": self.source_name,
                "listing_count": len(self.listing_urls),
                "events_found": len(events),
                "events_deduplicated": len(events) - len(unique_events),
                "events_valid": len(unique_events),
            },
        )
        return unique_events

    def _extract_events_from_listing(self, listing_url: str, html: str) -> list[DiscoveredEvent]:
        """Extract Brabanthallen events from agenda links and nearby content."""
        soup = BeautifulSoup(html, "html.parser")
        events: list[DiscoveredEvent] = []
        for anchor in soup.select("a[href*='/agenda/']"):
            href = anchor.get("href")
            if not href:
                continue
            absolute_url = urljoin(listing_url, href)
            if not re.search(r"/agenda/[a-z0-9-]+/?$", absolute_url):
                continue
            name = anchor.get_text(" ", strip=True)
            if not name or len(name) < 4:
                continue
            container = anchor.parent
            if container is None:
                continue
            context_text = container.get_text(" ", strip=True)
            start_date = self._parse_brabanthallen_date(context_text)
            if not start_date:
                continue
            event_type = self._extract_brabanthallen_type(context_text) or self._infer_event_type(name, context_text)
            description = context_text if context_text and context_text != name else None
            events.append(
                DiscoveredEvent(
                    name=name,
                    date=start_date,
                    end_date=self._parse_brabanthallen_end_date(context_text, start_date) or start_date,
                    location="Brabanthallen 's-Hertogenbosch, Nederland",
                    organizer="Brabanthallen",
                    organizer_website="https://www.brabanthallen.nl",
                    source_url=absolute_url,
                    description=description,
                    attendance=self._estimate_attendance(description),
                    event_type=event_type,
                    country="Nederland",
                    city="'s-Hertogenbosch",
                    source_name=self.source_name,
                )
            )
        return events

    def _parse_brabanthallen_date(self, text: str) -> Optional[dt_date]:
        """Parse Brabanthallen dates like '12 maart', '12 maart 2026' or '12 maart t/m 15 maart'."""
        lowered = re.sub(r"\s+", " ", text.lower())
        explicit = re.search(r"(\d{1,2})\s+([a-z]+)\s+(20\d{2})", lowered)
        if explicit:
            return self._parse_dutch_date(explicit.group(0))
        range_match = re.search(r"(\d{1,2})\s+([a-z]+)\s+t/m\s+(\d{1,2})\s+([a-z]+)", lowered)
        if range_match:
            start_day, start_month, _end_day, _end_month = range_match.groups()
            year = datetime.now().year
            return self._parse_dutch_date(f"{start_day} {start_month} {year}")
        month_day = re.search(r"(\d{1,2})\s+([a-z]+)", lowered)
        if month_day:
            year = datetime.now().year
            return self._parse_dutch_date(f"{month_day.group(1)} {month_day.group(2)} {year}")
        return None

    def _parse_brabanthallen_end_date(self, text: str, start_date: dt_date) -> Optional[dt_date]:
        """Parse Brabanthallen date ranges like '12 maart t/m 15 maart'."""
        lowered = re.sub(r"\s+", " ", text.lower())
        range_match = re.search(r"(\d{1,2})\s+([a-z]+)(?:\s+\d{4})?\s+t/m\s+(\d{1,2})\s+([a-z]+)", lowered)
        if not range_match:
            return None
        _start_day, _start_month, end_day, end_month = range_match.groups()
        return self._parse_dutch_date(f"{end_day} {end_month} {start_date.year}")

    def _extract_brabanthallen_type(self, text: str) -> Optional[str]:
        """Infer Brabanthallen-specific types from visible labels."""
        lowered = text.lower()
        mapping = {
            "publieksevenement": "festival",
            "muziekevenement": "festival",
            "publieksbeurs": "trade show",
            "vakbeurs": "trade show",
            "public event": "festival",
        }
        for keyword, event_type in mapping.items():
            if keyword in lowered:
                return event_type
        return None

    def _deduplicate_events(self, events: list[DiscoveredEvent]) -> list[DiscoveredEvent]:
        """Remove obvious duplicates from Brabanthallen listing data."""
        seen: set[tuple[str, Optional[dt_date], Optional[str]]] = set()
        unique_events: list[DiscoveredEvent] = []
        for event in events:
            key = (event.name.strip().lower(), event.date, (event.location or "").strip().lower())
            if not event.name or key in seen:
                continue
            seen.add(key)
            unique_events.append(event)
        return unique_events


class UitagendaRotterdamSource(LiveHTMLSource):
    """Discover events from Uitagenda Rotterdam."""

    source_name = "uitagenda_rotterdam"
    listing_urls = (
        "https://www.uitagendarotterdam.nl/en/agenda/",
        "https://www.uitagendarotterdam.nl/agenda/",
    )
    allowed_domains = ("uitagendarotterdam.nl",)
    link_selectors = ("a[href*='/agenda/']",)
    max_detail_urls = 50

    def _extract_listing_urls(self, listing_url: str, html: str) -> list[str]:
        """Extract real event detail pages from Uitagenda Rotterdam."""
        soup = BeautifulSoup(html, "html.parser")
        urls: list[str] = []
        for anchor in soup.select("a[href*='/agenda/']"):
            href = anchor.get("href")
            if not href:
                continue
            absolute = urljoin(listing_url, href)
            if re.search(r"/agenda/[a-z0-9-~]+/?$", absolute):
                urls.append(absolute)
        return urls

    def _extract_event_from_detail(self, detail_url: str) -> Optional[DiscoveredEvent]:
        """Extract Rotterdam event details from visible detail page blocks."""
        html = self._fetch_html(detail_url)
        if not html:
            return None
        soup = BeautifulSoup(html, "html.parser")
        ld_event = self._extract_json_ld_event(soup)
        name = self._pick_text(self._ld_value(ld_event, "name"), self._text(soup, "h1"), self._meta_content(soup, "og:title"))
        if not name:
            return None

        text = soup.get_text("\n", strip=True)
        start_date, end_date = self._parse_rotterdam_date_range(text)
        if not start_date:
            start_date = self._parse_date(self._ld_value(ld_event, "startDate"))
        if not start_date:
            return None
        if not end_date:
            end_date = self._parse_date(self._ld_value(ld_event, "endDate")) or start_date

        location_name = None
        city = "Rotterdam"
        location_match = re.search(r"Locatie\s+([^\n]+)", text, flags=re.IGNORECASE)
        if location_match:
            location_name = location_match.group(1).strip()

        description = self._pick_text(self._meta_content(soup, "description"), self._ld_value(ld_event, "description"))
        return DiscoveredEvent(
            name=name.strip(),
            date=start_date,
            end_date=end_date,
            location=self._build_location(location_name, city, "Nederland"),
            organizer=None,
            organizer_website=self._extract_organizer_url(soup),
            source_url=detail_url,
            description=description,
            attendance=self._estimate_attendance(description),
            event_type=self._infer_event_type(name, text),
            country="Nederland",
            city=city,
            source_name=self.source_name,
        )

    def _parse_rotterdam_date_range(self, text: str) -> tuple[Optional[dt_date], Optional[dt_date]]:
        """Parse Uitagenda Rotterdam dates like 'Sat 27 Jun' or 'Do 12 jun t/m Zo 15 jun'."""
        lowered = re.sub(r"\s+", " ", text.lower())
        months = {
            "jan": 1,
            "feb": 2,
            "mrt": 3,
            "apr": 4,
            "mei": 5,
            "jun": 6,
            "jul": 7,
            "aug": 8,
            "sep": 9,
            "okt": 10,
            "nov": 11,
            "dec": 12,
        }
        range_match = re.search(
            r"(?:ma|di|wo|do|vr|za|zo|mon|tue|wed|thu|fri|sat|sun)?\s*(\d{1,2})\s+([a-z]{3})\s+t/m\s+"
            r"(?:ma|di|wo|do|vr|za|zo|mon|tue|wed|thu|fri|sat|sun)?\s*(\d{1,2})\s+([a-z]{3})",
            lowered,
        )
        year = datetime.now().year
        if range_match:
            start_day, start_month, end_day, end_month = range_match.groups()
            start_month_num = months.get(start_month)
            end_month_num = months.get(end_month)
            if start_month_num and end_month_num:
                return dt_date(year, start_month_num, int(start_day)), dt_date(year, end_month_num, int(end_day))

        single_match = re.search(
            r"(?:ma|di|wo|do|vr|za|zo|mon|tue|wed|thu|fri|sat|sun)?\s*(\d{1,2})\s+([a-z]{3})",
            lowered,
        )
        if single_match:
            day, month_name = single_match.groups()
            month = months.get(month_name)
            if month:
                parsed = dt_date(year, month, int(day))
                return parsed, parsed
        return None, None


class IndebuurtAgendaSource(LiveHTMLSource):
    """Discover events from indebuurt city agenda pages."""

    source_name = "indebuurt_agenda"
    listing_urls = (
        "https://indebuurt.nl/amersfoort/agenda/",
        "https://indebuurt.nl/utrecht/agenda/",
        "https://indebuurt.nl/rotterdam/agenda/",
        "https://indebuurt.nl/amsterdam/agenda/",
        "https://indebuurt.nl/breda/agenda/",
        "https://indebuurt.nl/eindhoven/agenda/",
        "https://indebuurt.nl/denhaag/agenda/",
        "https://indebuurt.nl/haarlem/agenda/",
        "https://indebuurt.nl/nijmegen/agenda/",
        "https://indebuurt.nl/groningen/agenda/",
        "https://indebuurt.nl/maastricht/agenda/",
    )
    allowed_domains = ("indebuurt.nl",)
    link_selectors = ("a[href*='/agenda/']",)
    max_detail_urls = 80

    def _extract_listing_urls(self, listing_url: str, html: str) -> list[str]:
        """Extract indebuurt event detail URLs from city agenda pages."""
        soup = BeautifulSoup(html, "html.parser")
        urls: list[str] = []
        for anchor in soup.select("a[href*='/agenda/']"):
            href = anchor.get("href")
            if not href:
                continue
            absolute = urljoin(listing_url, href)
            if re.search(r"/agenda/[a-z0-9-~]+/?$", absolute):
                urls.append(absolute)
        return urls

    def _extract_event_from_detail(self, detail_url: str) -> Optional[DiscoveredEvent]:
        """Extract indebuurt event details from visible detail page blocks."""
        html = self._fetch_html(detail_url)
        if not html:
            return None
        soup = BeautifulSoup(html, "html.parser")
        ld_event = self._extract_json_ld_event(soup)
        name = self._pick_text(self._ld_value(ld_event, "name"), self._text(soup, "h1"), self._meta_content(soup, "og:title"))
        if not name:
            return None

        text = soup.get_text("\n", strip=True)
        start_date, end_date = self._parse_indebuurt_date_range(text)
        if not start_date:
            start_date = self._parse_date(self._ld_value(ld_event, "startDate"))
        if not start_date:
            return None
        if not end_date:
            end_date = self._parse_date(self._ld_value(ld_event, "endDate")) or start_date

        city = self._infer_indebuurt_city(detail_url, text)
        location_name = None
        location_match = re.search(r"Locatie\s+([^\n]+)", text, flags=re.IGNORECASE)
        if location_match:
            location_name = location_match.group(1).strip()
        description = self._pick_text(self._meta_content(soup, "description"), self._ld_value(ld_event, "description"))
        return DiscoveredEvent(
            name=name.strip(),
            date=start_date,
            end_date=end_date,
            location=self._build_location(location_name, city, "Nederland"),
            organizer=None,
            organizer_website=self._extract_organizer_url(soup),
            source_url=detail_url,
            description=description,
            attendance=self._estimate_attendance(description),
            event_type=self._infer_event_type(name, text),
            country="Nederland",
            city=city,
            source_name=self.source_name,
        )

    def _parse_indebuurt_date_range(self, text: str) -> tuple[Optional[dt_date], Optional[dt_date]]:
        """Parse indebuurt dates like 'Do 12 jun t/m Zo 15 jun'."""
        lowered = re.sub(r"\s+", " ", text.lower())
        months = {
            "jan": 1,
            "feb": 2,
            "mrt": 3,
            "apr": 4,
            "mei": 5,
            "jun": 6,
            "jul": 7,
            "aug": 8,
            "sep": 9,
            "okt": 10,
            "nov": 11,
            "dec": 12,
        }
        range_match = re.search(
            r"(?:ma|di|wo|do|vr|za|zo)\s*(\d{1,2})\s+([a-z]{3})\s+t/m\s+(?:ma|di|wo|do|vr|za|zo)\s*(\d{1,2})\s+([a-z]{3})",
            lowered,
        )
        year = datetime.now().year
        if range_match:
            start_day, start_month, end_day, end_month = range_match.groups()
            start_month_num = months.get(start_month)
            end_month_num = months.get(end_month)
            if start_month_num and end_month_num:
                return dt_date(year, start_month_num, int(start_day)), dt_date(year, end_month_num, int(end_day))

        single_match = re.search(r"(?:ma|di|wo|do|vr|za|zo)\s*(\d{1,2})\s+([a-z]{3})", lowered)
        if single_match:
            day, month_name = single_match.groups()
            month = months.get(month_name)
            if month:
                parsed = dt_date(year, month, int(day))
                return parsed, parsed
        return None, None

    def _infer_indebuurt_city(self, detail_url: str, text: str) -> Optional[str]:
        """Infer indebuurt city from URL or visible page text."""
        city_map = {
            "/amersfoort/": "Amersfoort",
            "/utrecht/": "Utrecht",
            "/rotterdam/": "Rotterdam",
            "/amsterdam/": "Amsterdam",
            "/breda/": "Breda",
            "/eindhoven/": "Eindhoven",
            "/denhaag/": "Den Haag",
            "/haarlem/": "Haarlem",
            "/nijmegen/": "Nijmegen",
            "/groningen/": "Groningen",
            "/maastricht/": "Maastricht",
        }
        for needle, city in city_map.items():
            if needle in detail_url:
                return city
        match = re.search(r"Locatie\s+([^\n]+)", text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip().split(",")[-1].strip()
        return None


class IamsterdamAgendaSource(LiveHTMLSource):
    """Discover events from the I amsterdam calendar."""

    source_name = "iamsterdam_agenda"
    listing_urls = ("https://www.iamsterdam.com/en/whats-on/calendar",)
    allowed_domains = ("iamsterdam.com",)
    link_selectors = ("a[href*='/whats-on/calendar/']", "a[href*='/calendar/']")
    max_detail_urls = 40

    def _is_relevant_event_url(self, url: str) -> bool:
        """Keep only real I amsterdam event detail pages."""
        lowered = url.lower()
        return "iamsterdam.com" in lowered and "/whats-on/calendar/" in lowered and lowered.count("/") > 5


class DenHaagAgendaSource(LiveHTMLSource):
    """Discover events from The Hague city agenda pages."""

    source_name = "denhaag_agenda"
    listing_urls = ("https://denhaag.com/en/calendar", "https://denhaag.com/nl/agenda")
    allowed_domains = ("denhaag.com",)
    link_selectors = ("a[href*='/calendar/']", "a[href*='/agenda/']")
    max_detail_urls = 40

    def _is_relevant_event_url(self, url: str) -> bool:
        """Keep only detail pages from the Den Haag agenda."""
        lowered = url.lower()
        return "denhaag.com" in lowered and any(token in lowered for token in ("/calendar/", "/agenda/")) and lowered.count("/") > 4


class UtrechtAgendaSource(LiveHTMLSource):
    """Discover events from Utrecht city agenda pages."""

    source_name = "utrecht_agenda"
    listing_urls = ("https://www.uitagendautrecht.nl/agenda",)
    allowed_domains = ("uitagendautrecht.nl",)
    link_selectors = ("a[href*='/agenda/']",)
    max_detail_urls = 40

    def _is_relevant_event_url(self, url: str) -> bool:
        """Keep only real Utrecht agenda detail pages."""
        lowered = url.lower()
        return "uitagendautrecht.nl" in lowered and "/agenda/" in lowered and lowered.count("/") > 4


class EindhovenAgendaSource(LiveHTMLSource):
    """Discover events from Eindhoven city agenda pages."""

    source_name = "eindhoven_agenda"
    listing_urls = ("https://www.thisiseindhoven.com/nl/zien-en-doen/agenda",)
    allowed_domains = ("thisiseindhoven.com",)
    link_selectors = ("a[href*='/agenda/']",)
    max_detail_urls = 40

    def _is_relevant_event_url(self, url: str) -> bool:
        """Keep only real Eindhoven agenda detail pages."""
        lowered = url.lower()
        return "thisiseindhoven.com" in lowered and "/agenda/" in lowered and lowered.count("/") > 4


class GroningenAgendaSource(LiveHTMLSource):
    """Discover events from Groningen city agenda pages."""

    source_name = "groningen_agenda"
    listing_urls = ("https://www.visitgroningen.nl/nl/doen/uitgaan/agenda",)
    allowed_domains = ("visitgroningen.nl",)
    link_selectors = ("a[href*='/agenda/']",)
    max_detail_urls = 40

    def _is_relevant_event_url(self, url: str) -> bool:
        """Keep only real Groningen agenda detail pages."""
        lowered = url.lower()
        return "visitgroningen.nl" in lowered and "/agenda/" in lowered and lowered.count("/") > 4


class BredaAgendaSource(LiveHTMLSource):
    """Discover events from Breda city agenda pages."""

    source_name = "breda_agenda"
    listing_urls = ("https://www.explorebreda.com/nl/agenda",)
    allowed_domains = ("explorebreda.com",)
    link_selectors = ("a[href*='/agenda']",)
    max_detail_urls = 40

    def _is_relevant_event_url(self, url: str) -> bool:
        """Keep only real Breda agenda detail pages."""
        lowered = url.lower()
        return "explorebreda.com" in lowered and "/agenda" in lowered and lowered.count("/") > 4


class MaastrichtAgendaSource(LiveHTMLSource):
    """Discover events from Maastricht city agenda pages."""

    source_name = "maastricht_agenda"
    listing_urls = ("https://www.visitmaastricht.com/nl/agenda",)
    allowed_domains = ("visitmaastricht.com",)
    link_selectors = ("a[href*='/agenda']",)
    max_detail_urls = 40

    def _is_relevant_event_url(self, url: str) -> bool:
        """Keep only real Maastricht agenda detail pages."""
        lowered = url.lower()
        return "visitmaastricht.com" in lowered and "/agenda" in lowered and lowered.count("/") > 4
