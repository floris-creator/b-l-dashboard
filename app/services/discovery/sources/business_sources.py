"""Live business/content lead sources for non-event discovery."""

from __future__ import annotations

import json
import re
import time
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from app.core.config import get_settings
from app.schemas.discovery import DiscoveredEvent
from app.services.location.service import LocationIntelligenceService
from app.services.discovery.sources.base import BaseEventSource


class LiveBusinessSource(BaseEventSource):
    """Base parser for business directory style listings."""

    listing_urls: tuple[str, ...] = ()
    allowed_domains: tuple[str, ...] = ()
    niche: str = "bedrijven met contentbehoefte"
    business_type: str = "business content opportunity"
    fetch_attempts: int = 3
    retry_sleep_seconds: float = 0.35

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Return normalized business leads from listing pages."""
        self.last_fetch_errors = []
        leads: list[DiscoveredEvent] = []
        for url in self.listing_urls:
            html = self._fetch_html(url)
            if not html:
                continue
            leads.extend(self._extract_businesses(url, html))
        return leads

    def _fetch_html(self, url: str) -> str | None:
        """Fetch public HTML for a business listing page."""
        cache = getattr(self, "_html_cache", None)
        if cache is None:
            cache = {}
            self._html_cache = cache
        if url in cache:
            return cache[url]

        last_error: Exception | None = None
        for attempt in range(1, self.fetch_attempts + 1):
            try:
                response = requests.get(
                    url,
                    timeout=20,
                    headers={
                        "User-Agent": (
                            "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0 Safari/537.36"
                        )
                    },
                )
                response.raise_for_status()
                cache[url] = response.text
                return response.text
            except Exception as exc:  # pragma: no cover - depends on external sites
                last_error = exc
                if attempt < self.fetch_attempts:
                    time.sleep(self.retry_sleep_seconds)

        error_text = str(last_error) if last_error else "onbekende fout"
        self.last_fetch_errors.append({"url": url, "error": error_text})
        self.logger.warning(
            "business_source_fetch_failed",
            extra={"source": self.source_name, "url": url, "error": error_text},
        )
        return None

    def _extract_businesses(self, listing_url: str, html: str) -> list[DiscoveredEvent]:
        """Extract business leads from a directory page."""
        soup = BeautifulSoup(html, "html.parser")
        leads: list[DiscoveredEvent] = []
        for card in soup.select("[data-business-card]"):
            name_node = card.select_one("[data-business-name]") or card.select_one(".business-name")
            if name_node is None:
                continue
            business_name = name_node.get_text(" ", strip=True)
            city = (card.get("data-city") or self._text(card, "[data-city], .business-city")) or None
            country = (card.get("data-country") or self._text(card, "[data-country], .business-country")) or "Nederland"
            detail_url = card.get("data-detail-url")
            source_url = urljoin(listing_url, detail_url) if detail_url else listing_url
            website = self._resolve_website(card, listing_url)
            description = self._text(card, "[data-business-summary], .business-summary")
            leads.append(
                DiscoveredEvent(
                    name=business_name,
                    lead_type="business lead",
                    event_type=self.business_type,
                    location=", ".join(part for part in [city, country] if part) or None,
                    organizer=business_name,
                    organizer_website=website,
                    source_url=source_url,
                    description=description,
                    country=country,
                    city=city,
                    source_name=self.source_name,
                    niche=self.niche,
                )
            )
        return leads

    def _resolve_website(self, card, listing_url: str) -> str | None:
        """Resolve the official business website when present."""
        explicit = card.get("data-website")
        if explicit:
            return explicit
        for anchor in card.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute = urljoin(listing_url, href)
            host = urlparse(absolute).netloc.lower()
            if self.allowed_domains and any(domain in host for domain in self.allowed_domains):
                continue
            return absolute
        return None

    def _text(self, node, selector: str) -> str | None:
        """Safely read text from an optional child node."""
        match = node.select_one(selector)
        if match is None:
            return None
        value = match.get_text(" ", strip=True)
        return value or None


class TreatwellBusinessSource(LiveBusinessSource):
    """Beauty/salon discovery for content and branding opportunities."""

    source_name = "treatwell_beauty"
    listing_urls = (
        "https://www.treatwell.nl/salons/plaats-amsterdam/",
        "https://www.treatwell.nl/salons/plaats-rotterdam/",
        "https://www.treatwell.nl/salons/plaats-utrecht/",
        "https://www.treatwell.nl/salons/plaats-eindhoven/",
        "https://www.treatwell.nl/salons/plaats-den-haag/",
        "https://www.treatwell.nl/salons/plaats-breda/",
        "https://www.treatwell.nl/salons/plaats-arnhem/",
        "https://www.treatwell.nl/salons/plaats-nijmegen/",
        "https://www.treatwell.nl/salons/plaats-haarlem/",
        "https://www.treatwell.nl/salons/plaats-tilburg/",
        "https://www.treatwell.nl/salons/plaats-maastricht/",
        "https://www.treatwell.nl/salons/plaats-amersfoort/",
        "https://www.treatwell.nl/salons/plaats-groningen/",
        "https://www.treatwell.nl/salons/plaats-zwolle/",
    )
    allowed_domains = ("treatwell.nl",)
    niche = "beauty & wellness"
    business_type = "beauty content opportunity"


class TheForkBusinessSource(LiveBusinessSource):
    """Restaurant and hospitality discovery for visual content opportunities."""

    source_name = "thefork_horeca"
    listing_urls = (
        "https://www.thefork.nl/restaurants/amsterdam-c415144",
        "https://www.thefork.nl/restaurants/rotterdam-c461116",
        "https://www.thefork.nl/restaurants/utrecht-c665338",
        "https://www.thefork.nl/restaurants/eindhoven-c170397",
        "https://www.thefork.nl/restaurants/den-haag-c131598",
        "https://www.thefork.nl/restaurants/breda-c67361",
        "https://www.thefork.nl/restaurants/haarlem-c217196",
        "https://www.thefork.nl/restaurants/maastricht-c330178",
        "https://www.thefork.nl/restaurants/nijmegen-c386110",
        "https://www.thefork.nl/restaurants/groningen-c206403",
    )
    allowed_domains = ("thefork.nl",)
    niche = "horeca & hospitality"
    business_type = "horeca content opportunity"


class FundaMakelaarBusinessSource(LiveBusinessSource):
    """Real estate agency discovery for branding and project content opportunities."""

    source_name = "funda_makelaars"
    listing_urls = (
        "https://www.funda.nl/makelaars/amsterdam/",
        "https://www.funda.nl/makelaars/rotterdam/",
        "https://www.funda.nl/makelaars/utrecht/",
        "https://www.funda.nl/makelaars/den-haag/",
        "https://www.funda.nl/makelaars/eindhoven/",
        "https://www.funda.nl/makelaars/breda/",
        "https://www.funda.nl/makelaars/haarlem/",
        "https://www.funda.nl/makelaars/maastricht/",
        "https://www.funda.nl/makelaars/amersfoort/",
        "https://www.funda.nl/makelaars/nijmegen/",
        "https://www.funda.nl/makelaars/groningen/",
    )
    allowed_domains = ("funda.nl",)
    niche = "vastgoed & projectontwikkeling"
    business_type = "vastgoed content opportunity"

    def _extract_businesses(self, listing_url: str, html: str) -> list[DiscoveredEvent]:
        """Extract makelaarskantoren from Funda city listing pages."""
        soup = BeautifulSoup(html, "html.parser")
        leads: list[DiscoveredEvent] = []
        for anchor in soup.select("a[href*='/makelaar/']"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute_url = urljoin(listing_url, href)
            if "/makelaar/" not in absolute_url:
                continue
            business_name = anchor.get_text(" ", strip=True)
            if not business_name or len(business_name) < 4:
                continue
            city = self._city_from_listing_url(listing_url)
            leads.append(
                DiscoveredEvent(
                    name=business_name,
                    lead_type="business lead",
                    event_type=self.business_type,
                    location=", ".join(part for part in [city, "Nederland"] if part) or None,
                    organizer=business_name,
                    organizer_website=None,
                    source_url=absolute_url,
                    description="Makelaarskantoor of vastgoedpartij met zichtbare branding- en contentkans.",
                    country="Nederland",
                    city=city,
                    source_name=self.source_name,
                    niche=self.niche,
                )
            )
        deduplicated: list[DiscoveredEvent] = []
        seen: set[str] = set()
        for lead in leads:
            key = f"{lead.name.lower()}::{lead.source_url}"
            if key in seen:
                continue
            seen.add(key)
            deduplicated.append(lead)
        return deduplicated

    def _city_from_listing_url(self, listing_url: str) -> str | None:
        """Infer city from a Funda makelaar listing URL."""
        for city in (
            "amsterdam",
            "rotterdam",
            "utrecht",
            "den-haag",
            "eindhoven",
            "breda",
            "haarlem",
            "maastricht",
            "amersfoort",
            "nijmegen",
            "groningen",
        ):
            if f"/{city}/" in listing_url:
                return city.replace("-", " ").title()
        return None


class LocatiesVenueBusinessSource(LiveBusinessSource):
    """Venue discovery from locaties.nl landing pages."""

    source_name = "locaties_venues"
    listing_urls = (
        "https://www.locaties.nl/landing/zaal-huren-voor-je-verjaardag-in-bergen-op-zoom",
        "https://www.locaties.nl/landing/zaal-huren-voor-je-verjaardag-in-velp-1",
        "https://www.locaties.nl/landing/zaal-huren-voor-je-verjaardag-in-zevenbergschen-hoek",
        "https://www.locaties.nl/landing/zaal-huren-voor-je-verjaardag-in-zuidschermer",
    )
    allowed_domains = ("locaties.nl",)
    niche = "eventlocaties & venues"
    business_type = "venue content opportunity"

    def _extract_businesses(self, listing_url: str, html: str) -> list[DiscoveredEvent]:
        """Extract venues and event locations from locaties.nl landing pages."""
        soup = BeautifulSoup(html, "html.parser")
        text_lines = [line.strip() for line in soup.get_text("\n").splitlines() if line.strip()]
        leads: list[DiscoveredEvent] = []
        for index, line in enumerate(text_lines):
            if len(line) < 4:
                continue
            if line.startswith(("Plaats ", "Capaciteit ", "Gemiddelde beoordeling")):
                continue
            if line.lower().startswith("zaal huren"):
                continue
            if index + 1 >= len(text_lines):
                continue
            next_line = text_lines[index + 1]
            if not next_line.startswith("Plaats "):
                continue
            city = next_line.replace("Plaats ", "", 1).strip()
            venue_name = line
            leads.append(
                DiscoveredEvent(
                    name=venue_name,
                    lead_type="business lead",
                    event_type=self.business_type,
                    location=", ".join(part for part in [city, "Nederland"] if part) or None,
                    organizer=venue_name,
                    organizer_website=None,
                    source_url=listing_url,
                    description="Eventlocatie of venue met terugkerende zichtbaarheid en doorlopende contentkans.",
                    country="Nederland",
                    city=city,
                    source_name=self.source_name,
                    niche=self.niche,
                )
            )

        deduplicated: list[DiscoveredEvent] = []
        seen: set[str] = set()
        for lead in leads:
            key = f"{lead.name.lower()}::{lead.city or ''}"
            if key in seen:
                continue
            seen.add(key)
            deduplicated.append(lead)
        return deduplicated


class OfficialVenueBusinessSource(BaseEventSource):
    """Curated first-party venue source based on official event location websites."""

    source_name = "official_venues"
    niche = "eventlocaties & venues"
    business_type = "venue content opportunity"
    OFFICIAL_VENUES = (
        {
            "name": "DeFabrique",
            "city": "Maarssen",
            "website": "https://www.defabrique.nl",
            "description": "Officiële eventlocatie met zakelijke events, congressen en merkproducties.",
        },
        {
            "name": "NBC Congrescentrum",
            "city": "Nieuwegein",
            "website": "https://www.nbccongrescentrum.nl",
            "description": "Congrescentrum met zakelijke events, beurzen en terugkerende corporate producties.",
        },
        {
            "name": "Werkspoorkathedraal",
            "city": "Utrecht",
            "website": "https://www.werkspoorkathedraal.nl",
            "description": "Industriële eventlocatie voor launches, congressen en merkactivaties.",
        },
        {
            "name": "De Rijtuigenloods",
            "city": "Amersfoort",
            "website": "https://www.derijtuigenloods.nl",
            "description": "Eventlocatie voor zakelijke events, congressen en bedrijfsbijeenkomsten.",
        },
        {
            "name": "Gooiland",
            "city": "Hilversum",
            "website": "https://www.gooiland.nl",
            "description": "Officiële venue voor evenementen, congressen en merkgerichte bijeenkomsten.",
        },
        {
            "name": "Flint",
            "city": "Amersfoort",
            "website": "https://www.flint.nl",
            "description": "Culturele en zakelijke eventlocatie met zichtbaarheid voor corporate en publieksproducties.",
        },
        {
            "name": "Midden Nederland Hallen",
            "city": "Barneveld",
            "website": "https://www.middelnederlandhallen.nl",
            "description": "Grote venue voor beurzen, zakelijke events en publieksproducties.",
        },
        {
            "name": "EXPO Greater Amsterdam",
            "city": "Vijfhuizen",
            "website": "https://www.expogreateramsterdam.nl",
            "description": "Beurs- en eventlocatie met internationale zakelijke events en exposities.",
        },
        {
            "name": "Van Nelle Fabriek",
            "city": "Rotterdam",
            "website": "https://www.vannellefabriekrotterdam.com",
            "description": "Officiële eventlocatie voor corporate events, congressen en merkactivaties.",
        },
        {
            "name": "Martiniplaza",
            "city": "Groningen",
            "website": "https://www.martiniplaza.nl",
            "description": "Venue voor congressen, beurzen, entertainment en zakelijke events.",
        },
        {
            "name": "Taets Art and Event Park",
            "city": "Zaandam",
            "website": "https://taets.com",
            "description": "Officiële eventlocatie voor festivals, merkactivaties en zakelijke events.",
        },
    )

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Return a stable set of official venue opportunities."""
        return [
            DiscoveredEvent(
                name=venue["name"],
                lead_type="business lead",
                event_type=self.business_type,
                location=f"{venue['city']}, Nederland",
                organizer=venue["name"],
                organizer_website=venue["website"],
                source_url=venue["website"],
                description=venue["description"],
                country="Nederland",
                city=venue["city"],
                source_name=self.source_name,
                niche=self.niche,
            )
            for venue in self.OFFICIAL_VENUES
        ]


class OfficialOrganizerBusinessSource(BaseEventSource):
    """Curated first-party organizers for festivals, congresses and business events."""

    source_name = "official_organizers"
    niche = "festival- en eventorganisatoren"
    business_type = "organizer content opportunity"
    OFFICIAL_ORGANIZERS = (
        {
            "name": "XSAGA",
            "city": "Amsterdam",
            "website": "https://www.xsaga.nl",
            "description": "Zakelijke eventorganisator voor merkactivaties, corporate events en grootschalige producties.",
            "niche": "zakelijke events & merkactivaties",
        },
        {
            "name": "High Profile Events",
            "city": "Den Bosch",
            "website": "https://www.highprofileevents.nl",
            "description": "Eventorganisator en eventmarketingpartij voor zakelijke events, congressen en merkcampagnes.",
            "niche": "zakelijke events & eventmarketing",
        },
        {
            "name": "EventSummit",
            "city": "Utrecht",
            "website": "https://www.eventsummit.nl",
            "description": "Officiële organisator van een zakelijke eventbeurs voor eventprofessionals en leveranciers.",
            "niche": "beurzen & zakelijke events",
        },
        {
            "name": "Easyfairs Nederland",
            "city": "Gorinchem",
            "website": "https://www.easyfairs.com/nl/",
            "description": "Internationale beursorganisator met meerdere vakbeurzen en zakelijke evenementen in Nederland.",
            "niche": "beurzen & congressen",
        },
        {
            "name": "ID&T",
            "city": "Amsterdam",
            "website": "https://www.id-t.com",
            "description": "Festivalorganisator met grootschalige dance events, merkbeleving en videopotentie.",
            "niche": "festivals & dance events",
        },
        {
            "name": "4PM Entertainment",
            "city": "Amsterdam",
            "website": "https://4pm-entertainment.com",
            "description": "Festival- en entertainmentorganisator met publieksgerichte events en social contentpotentie.",
            "niche": "festivals & publieks-events",
        },
    )

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Return a stable set of official organizer opportunities."""
        return [
            DiscoveredEvent(
                name=organizer["name"],
                lead_type="business lead",
                event_type=self.business_type,
                location=f"{organizer['city']}, Nederland",
                organizer=organizer["name"],
                organizer_website=organizer["website"],
                source_url=organizer["website"],
                description=organizer["description"],
                country="Nederland",
                city=organizer["city"],
                source_name=self.source_name,
                niche=organizer["niche"],
            )
            for organizer in self.OFFICIAL_ORGANIZERS
        ]


class IndebuurtGuideBusinessSource(LiveBusinessSource):
    """Local business discovery from indebuurt city guides."""

    source_name = "indebuurt_gids"
    listing_urls = (
        "https://indebuurt.nl/amersfoort/gids/",
        "https://indebuurt.nl/utrecht/gids/",
        "https://indebuurt.nl/rotterdam/gids/",
        "https://indebuurt.nl/amsterdam/gids/",
        "https://indebuurt.nl/breda/gids/",
        "https://indebuurt.nl/eindhoven/gids/",
        "https://indebuurt.nl/denhaag/gids/",
        "https://indebuurt.nl/haarlem/gids/",
        "https://indebuurt.nl/nijmegen/gids/",
    )
    allowed_domains = ("indebuurt.nl",)
    niche = "lokale bedrijven & zichtbaarheid"
    business_type = "local business content opportunity"
    max_detail_urls = 25

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Extract business leads from indebuurt city guide pages and a subset of detail pages."""
        self.last_fetch_errors = []
        leads: list[DiscoveredEvent] = []
        for listing_url in self.listing_urls:
            html = self._fetch_html(listing_url)
            if not html:
                continue
            leads.extend(self._extract_businesses(listing_url, html))
        deduplicated: list[DiscoveredEvent] = []
        seen: set[str] = set()
        for lead in leads:
            key = f"{lead.name.lower()}::{lead.city or ''}"
            if key in seen:
                continue
            seen.add(key)
            deduplicated.append(lead)
        return deduplicated

    def _extract_businesses(self, listing_url: str, html: str) -> list[DiscoveredEvent]:
        """Extract guide businesses from indebuurt listing pages and detail pages."""
        soup = BeautifulSoup(html, "html.parser")
        city = self._city_from_listing_url(listing_url)
        detail_urls: list[str] = []
        for anchor in soup.select("a[href*='/gids/']"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute_url = urljoin(listing_url, href)
            if absolute_url.rstrip("/") == listing_url.rstrip("/"):
                continue
            if re.search(r"/gids/[a-z0-9-~]+/?$", absolute_url):
                detail_urls.append(absolute_url)

        leads: list[DiscoveredEvent] = []
        for detail_url in list(dict.fromkeys(detail_urls))[: self.max_detail_urls]:
            detail_html = self._fetch_html(detail_url)
            if not detail_html:
                continue
            lead = self._extract_business_from_detail(detail_url, detail_html, city)
            if lead:
                leads.append(lead)
        return leads

    def _extract_business_from_detail(
        self,
        detail_url: str,
        html: str,
        default_city: str | None,
    ) -> DiscoveredEvent | None:
        """Extract a local business lead from an indebuurt detail page."""
        soup = BeautifulSoup(html, "html.parser")
        name = None
        header = soup.select_one("h1")
        if header is not None:
            name = header.get_text(" ", strip=True)
        if not name:
            return None
        text = soup.get_text("\n", strip=True)
        website = None
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute_url = urljoin(detail_url, href)
            if self.allowed_domains and any(domain in absolute_url for domain in self.allowed_domains):
                continue
            if any(token in absolute_url for token in ("facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com")):
                continue
            website = absolute_url
            break
        city = default_city or self._city_from_text(text)
        niche = self._niche_from_text(text)
        return DiscoveredEvent(
            name=name,
            lead_type="business lead",
            event_type=self.business_type,
            location=", ".join(part for part in [city, "Nederland"] if part) or None,
            organizer=name,
            organizer_website=website,
            source_url=detail_url,
            description=text[:400] if text else None,
            country="Nederland",
            city=city,
            source_name=self.source_name,
            niche=niche,
        )

    def _city_from_listing_url(self, listing_url: str) -> str | None:
        """Infer the city from the indebuurt guide URL."""
        for city in ("amersfoort", "utrecht", "rotterdam", "amsterdam", "breda", "eindhoven", "denhaag", "haarlem", "nijmegen"):
            if f"/{city}/gids/" in listing_url:
                return "Den Haag" if city == "denhaag" else city.title()
        return None

    def _city_from_text(self, text: str) -> str | None:
        """Infer a city from visible indebuurt detail content."""
        for city in ("Amersfoort", "Utrecht", "Rotterdam", "Amsterdam", "Breda", "Eindhoven", "Den Haag", "Haarlem", "Nijmegen"):
            if city.lower() in text.lower():
                return city
        return None

    def _niche_from_text(self, text: str) -> str:
        """Infer a useful niche label from visible indebuurt guide text."""
        lowered = text.lower()
        if any(token in lowered for token in ("beauty", "nagel", "salon", "wellness")):
            return "beauty & wellness"
        if any(token in lowered for token in ("restaurant", "horeca", "wijnbar", "bar", "café", "hotel")):
            return "horeca & hospitality"
        if any(token in lowered for token in ("winkel", "shop", "woonwinkel", "mode", "boutique")):
            return "retail & winkels"
        return self.niche


class EventplannerAgencyBusinessSource(LiveBusinessSource):
    """Agency and event partner discovery from Eventplanner category pages."""

    source_name = "eventplanner_agencies"
    listing_urls = (
        "https://www.eventplanner.nl/bedrijven/c_evenementenbureau.html",
        "https://www.eventplanner.nl/bedrijven/c_congresbureau.html",
        "https://www.eventplanner.nl/k6007_congresbureau.html",
    )
    allowed_domains = ("eventplanner.nl",)
    niche = "event agencies & corporate events"
    business_type = "agency content opportunity"
    max_detail_urls = 30
    search_attempts: int = 2

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Extract agency leads from the Eventplanner category page."""
        self.last_fetch_errors = []
        leads: list[DiscoveredEvent] = []
        for listing_url in self.listing_urls:
            html = self._fetch_html(listing_url)
            if not html:
                continue
            leads.extend(self._extract_businesses(listing_url, html))
        deduplicated: list[DiscoveredEvent] = []
        seen: set[str] = set()
        for lead in leads:
            key = f"{lead.name.lower()}::{lead.source_url}"
            if key in seen:
                continue
            seen.add(key)
            deduplicated.append(lead)
        return deduplicated

    def _extract_businesses(self, listing_url: str, html: str) -> list[DiscoveredEvent]:
        """Extract business leads from Eventplanner category listings."""
        soup = BeautifulSoup(html, "html.parser")
        detail_urls: list[str] = []
        for anchor in soup.select("a[href*='/bedrijven/']"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute_url = urljoin(listing_url, href)
            if re.search(r"/bedrijven/\d+_[a-z0-9-]+\.html$", absolute_url):
                detail_urls.append(absolute_url)

        leads: list[DiscoveredEvent] = []
        for detail_url in list(dict.fromkeys(detail_urls))[: self.max_detail_urls]:
            detail_html = self._fetch_html(detail_url)
            if not detail_html:
                continue
            lead = self._extract_business_from_detail(detail_url, detail_html)
            if lead:
                leads.append(lead)
        return leads

    def _extract_business_from_detail(self, detail_url: str, html: str) -> DiscoveredEvent | None:
        """Extract an agency lead from an Eventplanner detail page."""
        soup = BeautifulSoup(html, "html.parser")
        header = soup.select_one("h1")
        if header is None:
            return None
        name = header.get_text(" ", strip=True)
        if not name:
            return None
        text = soup.get_text("\n", strip=True)
        city = self._extract_city_from_text(text)
        website = self._extract_official_website(soup, detail_url)
        if not website:
            website = self._search_official_website(name=name, city=city, detail_url=detail_url)
        return DiscoveredEvent(
            name=name,
            lead_type="business lead",
            event_type=self.business_type,
            location=", ".join(part for part in [city, "Nederland"] if part) or None,
            organizer=name,
            organizer_website=website,
            source_url=detail_url,
            description=text[:500] if text else None,
            country="Nederland" if city else None,
            city=city,
            source_name=self.source_name,
            niche=self.niche,
        )

    def _extract_official_website(self, soup: BeautifulSoup, detail_url: str) -> str | None:
        """Extract the most likely official website from an Eventplanner detail page."""
        priority_labels = (
            "website",
            "officiële website",
            "official website",
            "bezoek website",
            "naar website",
            "homepage",
            "home page",
            "site",
            "organisator",
            "bedrijfssite",
        )
        candidates: list[tuple[int, str]] = []
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute_url = urljoin(detail_url, href)
            if not self._is_external_business_url(absolute_url):
                continue
            label = " ".join(
                filter(
                    None,
                    [
                        anchor.get_text(" ", strip=True),
                        anchor.get("title", ""),
                        anchor.get("aria-label", ""),
                        " ".join(anchor.get("class", [])),
                    ],
                )
            ).lower()
            score = 1
            if any(token in label for token in priority_labels):
                score += 4
            if anchor.get("target") == "_blank":
                score += 1
            if "nofollow" not in " ".join(anchor.get("rel", [])).lower():
                score += 1
            candidates.append((score, absolute_url))

        for script in soup.select("script[type='application/ld+json']"):
            raw = script.string or script.get_text(strip=True)
            if not raw:
                continue
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                continue
            for node in self._walk_schema_nodes(payload):
                for key in ("url", "sameAs"):
                    value = node.get(key)
                    if isinstance(value, str):
                        normalized = self._normalize_external_url(value, detail_url)
                        if normalized and self._is_external_business_url(normalized):
                            candidates.append((3, normalized))
                    elif isinstance(value, list):
                        for item in value:
                            if isinstance(item, str):
                                normalized = self._normalize_external_url(item, detail_url)
                                if normalized and self._is_external_business_url(normalized):
                                    candidates.append((2, normalized))

        if not candidates:
            return None
        candidates.sort(key=lambda item: item[0], reverse=True)
        seen: set[str] = set()
        for _score, candidate in candidates:
            normalized = candidate.rstrip("/")
            if normalized in seen:
                continue
            seen.add(normalized)
            return candidate
        return None

    def _search_official_website(self, *, name: str, city: str | None, detail_url: str) -> str | None:
        """Search for the official website when Eventplanner does not expose it directly."""
        cache = getattr(self, "_search_cache", None)
        if cache is None:
            cache = {}
            self._search_cache = cache
        cache_key = f"{name.lower()}::{(city or '').lower()}"
        if cache_key in cache:
            return cache[cache_key]

        query_parts = [name]
        if city:
            query_parts.append(city)
        query_parts.extend(["officiële website", "event"])
        query = " ".join(query_parts)

        search_urls = (
            ("https://html.duckduckgo.com/html/", {"q": query}),
            ("https://duckduckgo.com/html/", {"q": query}),
        )

        for search_url, params in search_urls[: self.search_attempts]:
            try:
                response = requests.get(
                    search_url,
                    params=params,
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
            website = self._extract_search_result_website(response.text, detail_url=detail_url)
            if website:
                cache[cache_key] = website
                return website

        cache[cache_key] = None
        return None

    def _extract_search_result_website(self, html: str, *, detail_url: str) -> str | None:
        """Extract the first plausible official website from a search result page."""
        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            candidate = self._normalize_search_result_url(href, base_url=detail_url)
            if not candidate or not self._is_external_business_url(candidate):
                continue
            return candidate
        return None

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
        absolute_url = urljoin(base_url, url)
        parsed = urlparse(absolute_url)
        if parsed.scheme not in {"http", "https"}:
            return None
        return absolute_url

    def _is_external_business_url(self, absolute_url: str) -> bool:
        """Keep only plausible official business URLs, not socials or aggregator pages."""
        lowered = absolute_url.lower()
        if "eventplanner.nl" in lowered:
            return False
        if any(token in lowered for token in ("facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com", "youtube.com", "tiktok.com")):
            return False
        if any(token in lowered for token in ("mailto:", "tel:", "wa.me", "whatsapp.com")):
            return False
        return True

    def _walk_schema_nodes(self, payload: object) -> list[dict]:
        """Flatten JSON-LD nodes into dict items."""
        if isinstance(payload, dict):
            nodes = [payload]
            graph = payload.get("@graph")
            if isinstance(graph, list):
                nodes.extend(item for item in graph if isinstance(item, dict))
            return nodes
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        return []

    def _extract_city_from_text(self, text: str) -> str | None:
        """Extract a Dutch city from the address line in Eventplanner detail text."""
        match = re.search(r"\b\d{4}\s?[A-Z]{2}\s+([A-Za-zÀ-ÿ'’ -]+),\s*Nederland\b", text)
        if match:
            return match.group(1).strip()
        return None


class EventplannerVenueBusinessSource(EventplannerAgencyBusinessSource):
    """Venue discovery from Eventplanner category pages."""

    source_name = "eventplanner_venues"
    listing_urls = (
        "https://www.eventplanner.nl/bedrijven/c_evenementenlocatie.html",
        "https://www.eventplanner.nl/bedrijven/c_congrescentrum.html",
        "https://www.eventplanner.nl/bedrijven/c_beurslocatie.html",
        "https://www.eventplanner.nl/k430_congrescentrum.html",
    )
    niche = "eventlocaties & venues"
    business_type = "venue content opportunity"


class EventplannerSupplierBusinessSource(EventplannerAgencyBusinessSource):
    """Supplier discovery from Eventplanner category pages."""

    source_name = "eventplanner_suppliers"
    listing_urls = (
        "https://www.eventplanner.nl/bedrijven/c_catering.html",
        "https://www.eventplanner.nl/bedrijven/c_techniek.html",
    )
    niche = "eventleveranciers & activaties"
    business_type = "supplier content opportunity"


class TelefoongidsMarketingBusinessSource(LiveBusinessSource):
    """Discovery from a broad local business directory for marketing and event service signals."""

    source_name = "telefoongids_marketing"
    listing_urls = (
        "https://www.detelefoongids.nl/zoeken/marketingbureau/amsterdam/",
        "https://www.detelefoongids.nl/zoeken/reclamebureau/rotterdam/",
        "https://www.detelefoongids.nl/zoeken/eventbureau/utrecht/",
        "https://www.detelefoongids.nl/zoeken/communicatiebureau/eindhoven/",
        "https://www.detelefoongids.nl/zoeken/marketingbureau/breda/",
    )
    allowed_domains = ("detelefoongids.nl",)
    niche = "lokale bedrijven & zichtbaarheid"
    business_type = "local business content opportunity"

    def _extract_businesses(self, listing_url: str, html: str) -> list[DiscoveredEvent]:
        """Extract directory businesses from Telefoongids-like result pages."""
        soup = BeautifulSoup(html, "html.parser")
        leads: list[DiscoveredEvent] = []
        city = self._city_from_listing_url(listing_url)
        for anchor in soup.select("a[href*='/bedrijven/'], a[href*='/bedrijf/']"):
            href = anchor.get("href", "").strip()
            name = anchor.get_text(" ", strip=True)
            if not href or not name or len(name) < 3:
                continue
            if any(token in name.lower() for token in ("route", "openingstijden", "telefoonnummer", "resultaten")):
                continue
            container = anchor.find_parent(["article", "li", "div", "section"]) or anchor
            detail_url = urljoin(listing_url, href)
            website = None
            for website_anchor in container.select("a[href]"):
                website_href = website_anchor.get("href", "").strip()
                if not website_href:
                    continue
                absolute_url = urljoin(listing_url, website_href)
                host = urlparse(absolute_url).netloc.lower()
                if any(domain in host for domain in self.allowed_domains):
                    continue
                if any(token in absolute_url for token in ("facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com")):
                    continue
                website = absolute_url
                break
            summary = container.get_text(" ", strip=True)
            leads.append(
                DiscoveredEvent(
                    name=name,
                    lead_type="business lead",
                    event_type=self.business_type,
                    location=", ".join(part for part in [city, "Nederland"] if part) or None,
                    organizer=name,
                    organizer_website=website,
                    source_url=detail_url,
                    description=summary[:400] if summary else None,
                    country="Nederland",
                    city=city,
                    source_name=self.source_name,
                    niche=self.niche,
                )
            )

        deduplicated: list[DiscoveredEvent] = []
        seen: set[str] = set()
        for lead in leads:
            key = f"{lead.name.lower()}::{lead.city or ''}"
            if key in seen:
                continue
            seen.add(key)
            deduplicated.append(lead)
        return deduplicated

    def _city_from_listing_url(self, listing_url: str) -> str | None:
        """Infer city from the Telefoongids search path."""
        for city in ("amsterdam", "rotterdam", "utrecht", "eindhoven", "breda"):
            if f"/{city}/" in listing_url:
                return city.title()
        return None


class GooglePlacesBusinessSource(BaseEventSource):
    """Nearby business discovery via Google Places around the configured B&L base location."""

    source_name = "google_places_local"
    niche = "lokale bedrijven & venues"
    business_type = "local business content opportunity"
    PLACE_KEYWORDS = (
        ("eventlocatie", "eventlocaties & venues", "venue content opportunity"),
        ("evenementenbureau", "event agencies & corporate events", "agency content opportunity"),
        ("marketingbureau", "marketing, merken & campagnes", "business content opportunity"),
        ("horeca", "horeca & hospitality", "horeca content opportunity"),
        ("restaurant", "horeca & hospitality", "horeca content opportunity"),
        ("beauty salon", "beauty & wellness", "beauty content opportunity"),
        ("makelaar", "vastgoed & projectontwikkeling", "vastgoed content opportunity"),
        ("projectontwikkelaar", "vastgoed & projectontwikkeling", "vastgoed content opportunity"),
        ("retail winkel", "retail & winkels", "local business content opportunity"),
        ("congreslocatie", "eventlocaties & venues", "venue content opportunity"),
    )

    def __init__(self) -> None:
        super().__init__()
        self.settings = get_settings()
        self.location_service = LocationIntelligenceService()
        self._details_cache: dict[str, dict | None] = {}

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Fetch nearby local business opportunities via Places search and details."""
        self.last_fetch_errors = []
        if not (self.settings.google_maps_enabled and self.settings.google_maps_api_key):
            return []
        base_coordinates = self.location_service._base_coordinates()
        if base_coordinates is None:
            self.last_fetch_errors.append({"url": "google_places", "error": "basislocatie niet beschikbaar"})
            return []

        leads: list[DiscoveredEvent] = []
        seen_place_ids: set[str] = set()
        for keyword, niche, business_type in self.PLACE_KEYWORDS:
            results = self._search_places(keyword, base_coordinates)
            for place in results[: self.settings.google_places_max_results_per_query]:
                place_id = place.get("place_id")
                if not place_id or place_id in seen_place_ids:
                    continue
                seen_place_ids.add(place_id)
                lead = self._lead_from_place(place, niche=niche, business_type=business_type)
                if lead is not None:
                    leads.append(lead)
        return leads

    def _search_places(self, keyword: str, base_coordinates: tuple[float, float]) -> list[dict]:
        """Run a nearby Places search for one keyword cluster."""
        lat, lng = base_coordinates
        try:
            response = requests.get(
                "https://maps.googleapis.com/maps/api/place/nearbysearch/json",
                params={
                    "keyword": keyword,
                    "location": f"{lat},{lng}",
                    "radius": self.settings.google_places_search_radius_meters,
                    "key": self.settings.google_maps_api_key,
                    "language": "nl",
                },
                timeout=12,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:  # pragma: no cover - depends on external API/network
            self.last_fetch_errors.append({"url": "google_places_nearbysearch", "error": str(exc)})
            self.logger.warning(
                "google_places_search_failed",
                extra={"source": self.source_name, "keyword": keyword, "error": str(exc)},
            )
            return []

        if payload.get("status") not in {"OK", "ZERO_RESULTS"}:
            self.last_fetch_errors.append({"url": "google_places_nearbysearch", "error": payload.get("status", "onbekend")})
            return []
        return payload.get("results", [])

    def _place_details(self, place_id: str) -> dict | None:
        """Fetch official website and richer metadata for a place."""
        if place_id in self._details_cache:
            return self._details_cache[place_id]
        try:
            response = requests.get(
                "https://maps.googleapis.com/maps/api/place/details/json",
                params={
                    "place_id": place_id,
                    "fields": "name,website,url,formatted_phone_number,business_status,types,editorial_summary",
                    "key": self.settings.google_maps_api_key,
                    "language": "nl",
                },
                timeout=12,
            )
            response.raise_for_status()
            payload = response.json()
        except Exception as exc:  # pragma: no cover - depends on external API/network
            self.last_fetch_errors.append({"url": "google_places_details", "error": str(exc)})
            self._details_cache[place_id] = None
            return None
        if payload.get("status") != "OK":
            self._details_cache[place_id] = None
            return None
        self._details_cache[place_id] = payload.get("result")
        return self._details_cache[place_id]

    def _lead_from_place(self, place: dict, *, niche: str, business_type: str) -> DiscoveredEvent | None:
        """Convert a place result into a normalized business lead."""
        name = place.get("name")
        place_id = place.get("place_id")
        geometry = place.get("geometry", {}).get("location", {})
        if not name or not place_id or "lat" not in geometry or "lng" not in geometry:
            return None
        details = self._place_details(place_id) or {}
        city = self._city_from_vicinity(place.get("vicinity")) or self._city_from_plus_code(place)
        source_url = details.get("url") or f"https://www.google.com/maps/place/?q=place_id:{place_id}"
        website = details.get("website")
        description_parts = []
        if editorial := details.get("editorial_summary", {}).get("overview"):
            description_parts.append(editorial)
        if place.get("types"):
            description_parts.append(f"Place types: {', '.join(place['types'][:4])}")
        if details.get("formatted_phone_number"):
            description_parts.append(f"Telefoon: {details['formatted_phone_number']}")
        return DiscoveredEvent(
            name=name,
            lead_type="business lead",
            event_type=business_type,
            location=", ".join(part for part in [city, "Nederland"] if part) or place.get("vicinity"),
            organizer=name,
            organizer_website=website,
            source_url=source_url,
            description=" ".join(description_parts)[:500] if description_parts else place.get("vicinity"),
            country="Nederland",
            city=city,
            source_name=self.source_name,
            niche=niche,
        )

    def _city_from_vicinity(self, vicinity: str | None) -> str | None:
        """Infer city from a Places vicinity string."""
        if not vicinity:
            return None
        parts = [part.strip() for part in vicinity.split(",") if part.strip()]
        return parts[-1] if parts else None

    def _city_from_plus_code(self, place: dict) -> str | None:
        """Fallback city extraction from plus code compound text."""
        compound = place.get("plus_code", {}).get("compound_code")
        if not compound or "," not in compound:
            return None
        return compound.split(",", 1)[1].strip()


class IndustryNewsSignalSource(LiveBusinessSource):
    """Discovery from Dutch event-industry news pages with launch/opening signals."""

    source_name = "industry_news_signals"
    listing_urls = (
        "https://www.events.nl/nieuws",
        "https://www.eventplanner.nl/nieuws/overzicht.html",
    )
    allowed_domains = ("events.nl", "eventplanner.nl")
    niche = "zakelijke zichtbaarheid & eventmarketing"
    business_type = "business content opportunity"
    max_detail_urls = 30
    SIGNAL_KEYWORDS = (
        "lanceert",
        "lancering",
        "opent",
        "opening",
        "nieuwe huisstijl",
        "nieuwe website",
        "nieuw creatief bureau",
        "samenwerking",
        "festival marketing",
        "merkactivatie",
        "venue",
    )

    def fetch_events(self) -> list[DiscoveredEvent]:
        """Extract launch/opening/news leads from event-industry news listings."""
        self.last_fetch_errors = []
        leads: list[DiscoveredEvent] = []
        for listing_url in self.listing_urls:
            html = self._fetch_html(listing_url)
            if not html:
                continue
            leads.extend(self._extract_businesses(listing_url, html))

        deduplicated: list[DiscoveredEvent] = []
        seen: set[str] = set()
        for lead in leads:
            key = f"{lead.name.lower()}::{lead.source_url}"
            if key in seen:
                continue
            seen.add(key)
            deduplicated.append(lead)
        return deduplicated

    def _extract_businesses(self, listing_url: str, html: str) -> list[DiscoveredEvent]:
        """Extract a subset of relevant news detail pages from listing pages."""
        soup = BeautifulSoup(html, "html.parser")
        detail_urls: list[str] = []
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute_url = urljoin(listing_url, href)
            if "/nieuws/" not in absolute_url:
                continue
            if absolute_url.rstrip("/") == listing_url.rstrip("/"):
                continue
            detail_urls.append(absolute_url)

        leads: list[DiscoveredEvent] = []
        for detail_url in list(dict.fromkeys(detail_urls))[: self.max_detail_urls]:
            detail_html = self._fetch_html(detail_url)
            if not detail_html:
                continue
            lead = self._extract_signal_from_detail(detail_url, detail_html)
            if lead:
                leads.append(lead)
        return leads

    def _extract_signal_from_detail(self, detail_url: str, html: str) -> DiscoveredEvent | None:
        """Extract a business opportunity signal from a news article."""
        soup = BeautifulSoup(html, "html.parser")
        title = None
        header = soup.select_one("h1")
        if header is not None:
            title = header.get_text(" ", strip=True)
        if not title:
            og_title = soup.find("meta", attrs={"property": "og:title"})
            title = og_title.get("content") if og_title else None
        if not title:
            return None

        lowered = title.lower()
        if not any(keyword in lowered for keyword in self.SIGNAL_KEYWORDS):
            return None

        description = None
        meta_description = soup.find("meta", attrs={"name": "description"})
        if meta_description is not None:
            description = meta_description.get("content")
        body_text = soup.get_text("\n", strip=True)
        organization_name = self._organization_from_title(title)
        city = self._city_from_text(body_text)
        website = None
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute_url = urljoin(detail_url, href)
            host = urlparse(absolute_url).netloc.lower()
            if any(host == domain or host.endswith(f".{domain}") for domain in self.allowed_domains):
                continue
            if any(token in absolute_url for token in ("facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com")):
                continue
            website = absolute_url
            break

        return DiscoveredEvent(
            name=organization_name or title,
            lead_type="business lead",
            event_type=self.business_type,
            location=", ".join(part for part in [city, "Nederland"] if part) or None,
            organizer=organization_name or title,
            organizer_website=website,
            source_url=detail_url,
            description=description or body_text[:500],
            country="Nederland" if city else None,
            city=city,
            source_name=self.source_name,
            niche=self._niche_from_title(title),
        )

    def _organization_from_title(self, title: str) -> str:
        """Extract the organization or brand name from a Dutch news title."""
        patterns = (
            r"^(.+?)\s+lanceert\b",
            r"^(.+?)\s+opent\b",
            r"^(.+?)\s+presenteert\b",
            r"^(.+?)\s+krijgt\b",
            r"^Nieuwe website voor\s+(.+)$",
            r"^Nieuwe naam\s+(.+)$",
        )
        for pattern in patterns:
            match = re.search(pattern, title, flags=re.IGNORECASE)
            if match:
                return match.group(1).strip(" :|-")
        return title

    def _city_from_text(self, text: str) -> str | None:
        """Infer a Dutch city from visible article content."""
        for city in (
            "Amsterdam",
            "Rotterdam",
            "Utrecht",
            "Den Haag",
            "Breda",
            "Eindhoven",
            "Haarlem",
            "Maastricht",
            "Amersfoort",
            "Groningen",
            "Nijmegen",
        ):
            if city.lower() in text.lower():
                return city
        return None

    def _niche_from_title(self, title: str) -> str:
        """Infer a practical niche from the article title."""
        lowered = title.lower()
        if "festival" in lowered:
            return "festival & entertainment"
        if "bureau" in lowered or "event" in lowered:
            return "event agencies & corporate events"
        if "locatie" in lowered or "venue" in lowered:
            return "eventlocaties & venues"
        return self.niche


class DeOndernemerNewsSignalSource(IndustryNewsSignalSource):
    """Discovery from entrepreneurship news with openings, growth and branding signals."""

    source_name = "deondernemer_news_signals"
    listing_urls = ("https://www.deondernemer.nl/nieuws",)
    allowed_domains = ("deondernemer.nl",)
    niche = "ondernemerschap & groei"
    SIGNAL_KEYWORDS = (
        "opent",
        "opening",
        "uitbreiding",
        "groeit",
        "lanceert",
        "nieuw concept",
        "franchise",
        "nieuwe vestiging",
        "ondernemer",
        "merk",
    )


class MKBServicedeskNewsSignalSource(IndustryNewsSignalSource):
    """Discovery from MKB and growth-oriented news pages."""

    source_name = "mkbservicedesk_news_signals"
    listing_urls = ("https://www.mkbservicedesk.nl/nieuws",)
    allowed_domains = ("mkbservicedesk.nl",)
    niche = "mkb & zichtbaarheid"
    SIGNAL_KEYWORDS = (
        "opening",
        "nieuwe vestiging",
        "groei",
        "lanceert",
        "campagne",
        "rebranding",
        "nieuwe website",
        "expansie",
    )


class MarketingTribuneNewsSignalSource(IndustryNewsSignalSource):
    """Discovery from marketing and brand news for content-heavy companies."""

    source_name = "marketingtribune_news_signals"
    listing_urls = ("https://www.marketingtribune.nl/nieuws/",)
    allowed_domains = ("marketingtribune.nl",)
    niche = "marketing, merken & campagnes"
    SIGNAL_KEYWORDS = (
        "campagne",
        "activatie",
        "merk",
        "lanceert",
        "opening",
        "event",
        "brand experience",
        "content",
        "social",
    )


class RetailNewsSignalSource(IndustryNewsSignalSource):
    """Retail and winkelnieuws discovery for openings and launches."""

    source_name = "retail_news_signals"
    listing_urls = (
        "https://www.retailtrends.nl/nieuws",
        "https://www.distrifood.nl/nieuws",
    )
    allowed_domains = ("retailtrends.nl", "distrifood.nl")
    niche = "retail & winkels"
    SIGNAL_KEYWORDS = (
        "opent",
        "opening",
        "lanceert",
        "nieuw concept",
        "flagship",
        "winkel",
        "store",
        "retail",
        "shop",
        "collectie",
    )


class HorecaNewsSignalSource(IndustryNewsSignalSource):
    """Horeca signal discovery for openings and concept launches."""

    source_name = "horeca_news_signals"
    listing_urls = (
        "https://www.missethoreca.nl/nieuws",
        "https://www.entree.nl/nieuws",
    )
    allowed_domains = ("missethoreca.nl", "entree.nl")
    niche = "horeca & hospitality"
    SIGNAL_KEYWORDS = (
        "opent",
        "opening",
        "horeca",
        "restaurant",
        "hotel",
        "bar",
        "beach club",
        "nieuw concept",
        "menu",
        "lanceert",
    )


class VastgoedNewsSignalSource(IndustryNewsSignalSource):
    """Vastgoed signal discovery for project launches and developments."""

    source_name = "vastgoed_news_signals"
    listing_urls = (
        "https://www.vastgoedmarkt.nl/nieuws",
        "https://propertynl.com/Nieuws",
    )
    allowed_domains = ("vastgoedmarkt.nl", "propertynl.com")
    niche = "vastgoed & projectontwikkeling"
    SIGNAL_KEYWORDS = (
        "lanceert",
        "nieuw project",
        "projectontwikkeling",
        "opening",
        "verkoop start",
        "nieuwbouw",
        "vastgoed",
        "ontwikkeling",
        "transformatie",
    )
