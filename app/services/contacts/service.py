"""Multi-source contact intelligence for event outreach."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Optional
from urllib.parse import quote_plus, urljoin, urlparse

import requests
from bs4 import BeautifulSoup

from app.schemas.lead import ContactInsight, LeadCandidate


class ContactIntelligenceService:
    """Research, rank and select contacts for outreach."""

    EMAIL_PATTERN = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
    PHONE_PATTERN = re.compile(r"(\+?\d[\d\s()-]{7,}\d)")
    URL_PATTERN = re.compile(r"https://[^\s\"'<>]+")
    GENERIC_INBOX_PREFIXES = (
        "info@",
        "contact@",
        "hello@",
        "sales@",
        "office@",
        "admin@",
        "support@",
        "booking@",
        "bookings@",
        "reservations@",
        "reserveringen@",
        "receptie@",
        "reception@",
        "vrienden@",
        "friends@",
        "apply@",
        "jobs@",
        "careers@",
        "vacatures@",
        "hr@",
        "service@",
        "parking@",
        "facturen@",
        "invoice@",
        "billing@",
        "accounts@",
        "finance@",
        "privacy@",
        "legal@",
        "webmaster@",
        "noreply@",
        "no-reply@",
    )
    NON_PERSON_NAME_TOKENS = {
        "den haag",
        "amsterdam",
        "utrecht",
        "rotterdam",
        "eindhoven",
        "groningen",
        "maastricht",
        "breda",
        "laan",
        "straat",
        "plein",
        "museum",
        "theater",
        "festival",
        "kassa",
        "service",
        "receptie",
        "stichting",
        "the nationale",
        "het nationale theater",
        "theater",
        "museum",
        "city hall",
        "festival",
        "congres",
        "venue",
        "hall",
        "foundation",
        "forum",
        "centrum",
        "center",
        "report",
        "market report",
        "plan je",
        "directly",
        "request",
        "requests",
        "stel",
        "vraag",
        "book",
        "book now",
        "kom",
        "please specify",
        "specify",
        "hij",
        "hembrug",
        "vijfhuizen",
    }
    NON_PERSON_PHRASES = (
        "plan je event",
        "kom langs",
        "request info",
        "request quote",
        "please specify",
        "market report",
        "directly request",
        "stel je vraag",
        "boek direct",
        "book now",
        "call us",
    )
    AGGREGATOR_DOMAINS = {
        "festivalinfo.nl",
        "denhaag.com",
        "eventbrite.nl",
        "eventbrite.com",
        "evenementen.nl",
        "meetup.com",
        "events.nl",
        "iamsterdam.com",
        "indebuurt.nl",
    }
    SOCIAL_DOMAINS = {
        "linkedin.com",
        "facebook.com",
        "instagram.com",
        "x.com",
        "twitter.com",
        "youtube.com",
        "tiktok.com",
    }
    LIVE_PAGE_TIMEOUT = 6
    LIVE_PAGE_ATTEMPTS = 2
    MAX_LIVE_PAGES = 10
    HEURISTIC_PATHS = (
        "/contact",
        "/contact-us",
        "/contacteer-ons",
        "/over-ons",
        "/about",
        "/about-us",
        "/about/team",
        "/about/people",
        "/about/our-team",
        "/team",
        "/ons-team",
        "/our-team",
        "/our-people",
        "/people",
        "/staff",
        "/crew",
        "/leadership",
        "/management",
        "/management-team",
        "/contactgegevens",
        "/organisatie/contact",
        "/organisatie/over-ons",
        "/company",
        "/who-we-are",
        "/ons-verhaal",
        "/marketing",
        "/marketing-team",
        "/communicatie",
        "/communications",
        "/events",
        "/event",
        "/event-team",
        "/festival",
        "/impressie",
        "/organisatie",
        "/organizer",
        "/organisatie/team",
        "/about/team",
        "/team/marketing",
        "/team/events",
        "/zakelijk",
        "/zakelijk/contact",
        "/zakelijk/events",
        "/corporate-events",
        "/events/contact",
        "/congres",
        "/congres/contact",
        "/beurs",
        "/partners",
        "/partner",
        "/sponsors",
        "/sponsor",
        "/press",
        "/pers",
        "/pers/contact",
        "/media",
        "/newsroom",
    )
    PRIORITY_ROLES = {
        "head of marketing": 1.0,
        "marketing lead": 0.98,
        "marketing manager": 0.95,
        "head of events": 0.94,
        "event manager": 0.9,
        "head of operations": 0.9,
        "operations manager": 0.84,
        "commercial manager": 0.89,
        "partnerships manager": 0.88,
        "brand manager": 0.86,
        "head of communications": 0.85,
        "communications manager": 0.84,
        "communicatie specialist": 0.84,
        "content manager": 0.83,
        "creative director": 0.82,
        "producer": 0.8,
        "founder": 0.83,
        "owner": 0.83,
        "managing director": 0.81,
    }
    SOURCE_RELIABILITY = {
        "official website": 1.0,
        "team page": 0.98,
        "about page": 0.95,
        "contact page": 0.93,
        "media page": 0.92,
        "organizer page": 0.92,
        "linkedin company page": 0.82,
        "linkedin employee profile": 0.84,
        "facebook page": 0.72,
        "instagram bio": 0.7,
        "x bio": 0.68,
        "kvk listing": 0.74,
        "news article": 0.7,
        "press release": 0.77,
        "partner page": 0.75,
        "sponsor page": 0.75,
    }
    TIER_SOURCE_MAP = {
        "tier1": {
            "official-website": "official website",
            "team-page": "team page",
            "about-page": "about page",
            "contact-page": "contact page",
            "media-page": "media page",
            "organizer-page": "organizer page",
        },
        "tier2": {
            "linkedin-company": "linkedin company page",
            "linkedin-employee": "linkedin employee profile",
            "facebook-page": "facebook page",
            "instagram-bio": "instagram bio",
            "x-bio": "x bio",
        },
        "tier3": {
            "kvk-listing": "kvk listing",
            "news-article": "news article",
            "press-release": "press release",
            "partner-page": "partner page",
            "sponsor-page": "sponsor page",
        },
    }

    def find_contacts(self, lead: LeadCandidate) -> LeadCandidate:
        """Run multi-source contact research and rank results."""
        candidates = self._research_candidates(lead)
        ranked_contacts = self._rank_contacts(candidates, lead)
        direct_contacts = [contact for contact in ranked_contacts if self._has_direct_outreach_channel(contact)]
        email_contacts = [contact for contact in direct_contacts if contact.email]
        trusted_primary_contacts = [contact for contact in email_contacts if self._is_primary_candidate(contact, lead)]
        trusted_direct_contacts = [
            contact
            for contact in direct_contacts
            if not contact.email
            and contact.linkedin_url
            and self._role_relevance_score(contact.role) >= 0.75
            and contact.confidence_score >= 0.6
        ]
        fallback_email_contact = self._select_fallback_contact(
            [
                contact
                for contact in ranked_contacts
                if contact.email
                and (
                    contact.is_generic_inbox
                    or self._email_domain_match_score(
                        contact.email,
                        lead.organization_website,
                        lead.source_url,
                    )
                    >= 1.0
                )
            ]
        )

        lead.contacts = ranked_contacts
        lead.primary_contact = (
            trusted_primary_contacts[0]
            if trusted_primary_contacts
            else (trusted_direct_contacts[0] if trusted_direct_contacts else None)
        )
        lead.secondary_contact = (
            trusted_primary_contacts[1]
            if len(trusted_primary_contacts) > 1
            else (
                email_contacts[0]
                if email_contacts and (lead.primary_contact is None or email_contacts[0] != lead.primary_contact)
                else (fallback_email_contact or (direct_contacts[0] if direct_contacts else None))
            )
        )
        lead.fallback_contact = fallback_email_contact or self._select_fallback_contact(ranked_contacts)
        lead.contact_research_summary = self._build_contact_research_summary(lead)
        return lead

    def _research_candidates(self, lead: LeadCandidate) -> list[ContactInsight]:
        """Collect candidates from multiple source tiers."""
        detail_path = Path(lead.detail_source_path) if lead.detail_source_path else None
        if not detail_path or not detail_path.exists():
            live_candidates = self._research_live_candidates(lead)
            return self._merge_duplicate_candidates(live_candidates or self._fallback_candidates(lead))

        soup = BeautifulSoup(detail_path.read_text(encoding="utf-8"), "html.parser")
        collected = []
        collected.extend(self._extract_structured_contacts(soup, "tier1", lead))
        collected.extend(self._extract_structured_contacts(soup, "tier2", lead))
        collected.extend(self._extract_structured_contacts(soup, "tier3", lead))
        collected.extend(self._extract_generic_page_contacts(soup, lead))
        return self._merge_duplicate_candidates(collected)

    def _research_live_candidates(self, lead: LeadCandidate) -> list[ContactInsight]:
        """Collect contact candidates from live public pages."""
        candidates: list[ContactInsight] = []
        page_payloads = self._collect_live_page_payloads(lead)
        if not page_payloads:
            return []

        for payload in page_payloads:
            soup = BeautifulSoup(payload["html"], "html.parser")
            source = payload["source"]
            page_url = payload["url"]
            page_text = soup.get_text(" ", strip=True)
            raw_text = soup.get_text("\n", strip=True)
            phone = self._extract_phone(page_text)
            candidates.extend(self._extract_schema_contacts(soup, lead, source, page_url, phone))
            candidates.extend(self._extract_mailto_contacts(soup, lead, source, page_url, phone))
            candidates.extend(self._extract_named_role_contacts(soup, lead, source, page_url))

            emails = set(self._extract_emails(page_text))
            emails.update(
                self._clean_email_candidate(link.get("href", "").replace("mailto:", "").strip())
                for link in soup.select("a[href^='mailto:']")
                if link.get("href")
            )
            for email in sorted(email for email in emails if email):
                email_context = self._context_for_email(raw_text, email)
                candidates.append(
                    ContactInsight(
                        full_name=self._name_from_context(email_context),
                        role=self._role_from_context(email_context) or self._role_from_email(email, source),
                        company=lead.organization_name,
                        email=email,
                        phone=phone,
                        source=source,
                        source_type=self._source_type_for_label(source),
                        confidence_label="medium",
                        verification_notes=f"Live contact gevonden op {page_url}.",
                        notes=(
                            f"Afgeleid van live pagina: {source}."
                            + (f" Context: {email_context[:180]}" if email_context else "")
                        ),
                        source_confirmations=1,
                        is_generic_inbox=self._is_generic_email(email),
                    )
                )

            for social_source, social_url in self._extract_social_links(soup, page_url).items():
                candidates.append(
                    ContactInsight(
                        full_name=self._name_from_linkedin_url(social_url),
                        role=self._role_from_social_source(social_source),
                        company=lead.organization_name,
                        phone=phone if social_source == "contact page" else None,
                        linkedin_url=social_url if "linkedin" in social_source else None,
                        source=social_source,
                        source_type=self._source_type_for_label(social_source),
                        confidence_label="medium",
                        verification_notes=f"Publieke profielverwijzing gevonden op {page_url}.",
                        notes="Bruikbaar als aanvullend outreachkanaal of handmatige research-ingang.",
                        source_confirmations=1,
                        is_generic_inbox=False,
                    )
                )

            if phone and not emails:
                candidates.append(
                    ContactInsight(
                        full_name=None,
                        role=self._role_from_source(source),
                        company=lead.organization_name,
                        phone=phone,
                        source=source,
                        source_type=self._source_type_for_label(source),
                        confidence_label="medium",
                        verification_notes=f"Telefoonnummer gevonden op {page_url}.",
                        notes="Geen e-mail gevonden, maar telefoonnummer is bruikbaar voor handmatige opvolging.",
                        source_confirmations=1,
                        is_generic_inbox=False,
                    )
                )

        if not any(candidate.email for candidate in candidates):
            candidates.extend(self._fallback_candidates(lead))

        return candidates

    def _collect_live_page_payloads(self, lead: LeadCandidate) -> list[dict[str, str]]:
        """Fetch the homepage and a few relevant subpages for live contact research."""
        seed_urls = []
        website_domain = self._extract_domain(lead.organization_website)
        if lead.organization_website and website_domain and not self._is_social_domain(website_domain):
            seed_urls.append(("official website", lead.organization_website))
            root_url = self._root_url_for_website(lead.organization_website)
            if root_url:
                if root_url != self._normalize_url(lead.organization_website):
                    seed_urls.append(("official website", root_url))
        elif lead.organization_name or lead.event_name:
            searched_website = self._search_official_website_for_lead(lead)
            if searched_website:
                seed_urls.append(("official website", searched_website))
                root_url = self._root_url_for_website(searched_website)
                if root_url and root_url != self._normalize_url(searched_website):
                    seed_urls.append(("official website", root_url))
        source_domain = self._extract_domain(lead.source_url)
        if lead.source_url:
            seed_urls.append(("source page", lead.source_url))
        if lead.source_url and source_domain and not self._is_aggregator_domain(source_domain) and not self._is_social_domain(source_domain):
            source_root_url = self._root_url_for_website(lead.source_url)
            if source_root_url:
                seed_urls.append(("official website", source_root_url))
        if lead.source_url and source_domain and not self._is_aggregator_domain(source_domain) and (
            website_domain is None or source_domain == website_domain
        ):
            seed_urls.append(("organizer page", lead.source_url))

        payloads: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        queue: list[tuple[str, str]] = list(dict.fromkeys(seed_urls))

        while queue and len(payloads) < self.MAX_LIVE_PAGES:
            source, url = queue.pop(0)
            normalized_url = self._normalize_url(url)
            if not normalized_url or normalized_url in seen_urls:
                continue
            seen_urls.add(normalized_url)
            html = self._fetch_live_page(normalized_url)
            if not html:
                continue

            payloads.append({"source": source, "url": normalized_url, "html": html})
            soup = BeautifulSoup(html, "html.parser")
            for linked_source, linked_url in self._discover_relevant_links(soup, normalized_url):
                if linked_url not in seen_urls:
                    queue.append((linked_source, linked_url))
            for linked_source, linked_url in self._discover_external_brand_links(
                html,
                normalized_url,
                lead.organization_name,
            ):
                if linked_url not in seen_urls:
                    queue.append((linked_source, linked_url))

        if len(payloads) < self.MAX_LIVE_PAGES:
            for linked_source, linked_url in self._search_internal_people_pages(lead):
                if linked_url in seen_urls:
                    continue
                normalized_url = self._normalize_url(linked_url)
                if not normalized_url:
                    continue
                seen_urls.add(normalized_url)
                html = self._fetch_live_page(normalized_url)
                if not html:
                    continue
                payloads.append({"source": linked_source, "url": normalized_url, "html": html})
                if len(payloads) >= self.MAX_LIVE_PAGES:
                    break

        return payloads

    def _heuristic_root_paths(self, root_url: str) -> list[tuple[str, str]]:
        """Generate likely contact/about/team URLs even when a site does not link them clearly."""
        guesses: list[tuple[str, str]] = []
        for path in self.HEURISTIC_PATHS:
            label = "official website"
            if "contact" in path:
                label = "contact page"
            elif "team" in path:
                label = "team page"
            elif path in {"/over-ons", "/about", "/about-us"}:
                label = "about page"
            elif "partner" in path:
                label = "partner page"
            elif "sponsor" in path:
                label = "sponsor page"
            elif path in {"/press", "/pers", "/media", "/newsroom"}:
                label = "media page"
            elif path in {"/organisatie", "/organizer"}:
                label = "organizer page"
            guesses.append((label, f"{root_url.rstrip('/')}{path}"))
        return guesses

    def _discover_relevant_links(self, soup: BeautifulSoup, base_url: str) -> list[tuple[str, str]]:
        """Find a few relevant internal contact/about/team pages."""
        keywords = {
            "contact": "contact page",
            "contact us": "contact page",
            "contact-us": "contact page",
            "contacteer": "contact page",
            "about": "about page",
            "about us": "about page",
            "about-us": "about page",
            "over-ons": "about page",
            "team": "team page",
            "leadership": "team page",
            "people": "team page",
            "staff": "team page",
            "crew": "team page",
            "management": "team page",
            "operations": "team page",
            "marketing": "team page",
            "brand": "team page",
            "communicatie": "team page",
            "communications": "team page",
            "company": "about page",
            "organisatie": "organizer page",
            "organizer": "organizer page",
            "zakelijk": "organizer page",
            "corporate": "organizer page",
            "congres": "organizer page",
            "beurs": "organizer page",
            "venue hire": "organizer page",
            "events venue": "organizer page",
            "media": "media page",
            "pers": "media page",
            "press": "media page",
            "newsroom": "media page",
            "communications": "media page",
            "partner": "partner page",
            "partners": "partner page",
            "sponsor": "sponsor page",
            "sponsors": "sponsor page",
        }
        base_domain = self._extract_domain(base_url)
        links: list[tuple[str, str]] = []
        external_candidate_count = 0
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute_url = urljoin(base_url, href)
            absolute_domain = self._extract_domain(absolute_url)
            label_parts = [
                href,
                anchor.get_text(" ", strip=True),
                anchor.get("title", ""),
                anchor.get("aria-label", ""),
                anchor.get("rel", ""),
                anchor.get("data-testid", ""),
                " ".join(anchor.get("class", [])) if isinstance(anchor.get("class"), list) else "",
            ]
            haystack = " ".join(str(part) for part in label_parts if part).lower()
            if absolute_domain and absolute_domain != base_domain:
                if external_candidate_count >= 2:
                    continue
                if any(token in haystack for token in ("website", "site", "organizer", "organisatie", "company")):
                    if not any(token in absolute_url.lower() for token in ("facebook.com", "instagram.com", "linkedin.com", "twitter.com", "x.com")):
                        links.append(("official website", absolute_url))
                        external_candidate_count += 1
                continue
            for keyword, source in keywords.items():
                if keyword in haystack:
                    links.append((source, absolute_url))
                    break
            if len(links) >= self.MAX_LIVE_PAGES:
                break
        deduplicated: list[tuple[str, str]] = []
        seen_urls: set[str] = set()
        for source, url in links:
            if url in seen_urls:
                continue
            seen_urls.add(url)
            deduplicated.append((source, url))
        return deduplicated

    def _discover_external_brand_links(
        self,
        html: str,
        base_url: str,
        organization_name: Optional[str],
    ) -> list[tuple[str, str]]:
        """Pick external brand or press domains from raw HTML when microsites hide them outside anchors."""
        base_domain = self._extract_domain(base_url)
        brand_tokens = self._brand_tokens(organization_name)
        if not brand_tokens:
            return []

        candidates: list[tuple[str, str]] = []
        seen_urls: set[str] = set()
        for raw_url in self.URL_PATTERN.findall(html):
            url = raw_url.replace("&amp;", "&").rstrip(".,;)")
            domain = self._extract_domain(url)
            lowered = url.lower()
            if not domain or domain == base_domain:
                continue
            if any(token in lowered for token in ("linkedin.com", "facebook.com", "instagram.com", "twitter.com", "x.com")):
                continue
            if any(token in domain for token in ("images.", "static.", "cdn.")):
                continue
            if any(lowered.endswith(extension) for extension in (".jpg", ".jpeg", ".png", ".svg", ".gif", ".webp", ".css", ".js")):
                continue
            if not any(token in lowered for token in brand_tokens):
                continue
            source = "media page" if "press" in lowered or "news" in lowered else "official website"
            if url in seen_urls:
                continue
            seen_urls.add(url)
            candidates.append((source, url))
            if len(candidates) >= 2:
                break
        return candidates

    def _extract_social_links(self, soup: BeautifulSoup, base_url: str) -> dict[str, str]:
        """Extract social/company profile links from a page."""
        social_links: dict[str, str] = {}
        mapping = {
            "linkedin.com/company/": "linkedin company page",
            "linkedin.com/in/": "linkedin employee profile",
            "linkedin.com/pub/": "linkedin employee profile",
            "facebook.com": "facebook page",
            "instagram.com": "instagram bio",
            "x.com": "x bio",
            "twitter.com": "x bio",
        }
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            absolute_url = urljoin(base_url, href)
            lowered_url = absolute_url.lower()
            if any(token in lowered_url for token in ("sharearticle", "sharer.php", "/share?")):
                continue
            for domain_token, source in mapping.items():
                if domain_token in lowered_url and source not in social_links:
                    social_links[source] = absolute_url
        return social_links

    def _fetch_live_page(self, url: str) -> Optional[str]:
        """Fetch a live public page for contact research."""
        for attempt in range(1, self.LIVE_PAGE_ATTEMPTS + 1):
            try:
                response = requests.get(
                    url,
                    timeout=self.LIVE_PAGE_TIMEOUT,
                    headers={"User-Agent": "Mozilla/5.0"},
                )
                response.raise_for_status()
                return response.text
            except Exception:
                if attempt >= self.LIVE_PAGE_ATTEMPTS:
                    return None
        return None

    def _search_official_website_for_lead(self, lead: LeadCandidate) -> Optional[str]:
        """Search the web for an official website when the lead does not provide one."""
        cache = getattr(self, "_search_cache", None)
        if cache is None:
            cache = {}
            self._search_cache = cache
        org_or_event = lead.organization_name or lead.event_name or ""
        lead_location = getattr(lead, "location", None) or lead.city
        query_variants = [
            " ".join(part for part in [org_or_event, lead_location, "officiële website"] if part).strip(),
            " ".join(part for part in [org_or_event, lead_location, "organisatie"] if part).strip(),
            " ".join(part for part in [org_or_event, lead_location, "festival"] if part).strip(),
            " ".join(part for part in [org_or_event, lead_location, "contact"] if part).strip(),
            " ".join(part for part in [org_or_event, lead_location, "over ons"] if part).strip(),
        ]
        query_variants = [query for query in query_variants if query]
        cache_key = "||".join(query_variants)
        if cache_key in cache:
            return cache[cache_key]

        for query in query_variants:
            for search_url, params in (
                ("https://html.duckduckgo.com/html/", {"q": query}),
                ("https://duckduckgo.com/html/", {"q": query}),
            ):
                try:
                    response = requests.get(
                        search_url,
                        params=params,
                        timeout=10,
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
                website = self._extract_search_result_website(response.text, base_url=lead.source_url or "")
                if website:
                    cache[cache_key] = website
                    return website

        cache[cache_key] = None
        return None

    def _search_internal_people_pages(self, lead: LeadCandidate) -> list[tuple[str, str]]:
        """Search explicitly for team/about/management pages on the official domain."""
        website = lead.organization_website or self._search_official_website_for_lead(lead)
        domain = self._extract_non_aggregator_domain(website)
        if not domain:
            return []

        cache = getattr(self, "_people_page_search_cache", None)
        if cache is None:
            cache = {}
            self._people_page_search_cache = cache
        cache_key = "::".join(
            [
                (lead.organization_name or "").strip().lower(),
                domain,
            ]
        )
        if cache_key in cache:
            return cache[cache_key]

        org_name = (lead.organization_name or lead.event_name or "").strip()
        query_variants = (
            f'site:{domain} "{org_name}" team',
            f'site:{domain} "{org_name}" about',
            f'site:{domain} "{org_name}" "over ons"',
            f'site:{domain} "{org_name}" management',
            f'site:{domain} "{org_name}" marketing',
            f'site:{domain} "{org_name}" communicatie',
            f'site:{domain} "{org_name}" contact',
            f'site:{domain} "{org_name}" "event team"',
            f'site:{domain} "{org_name}" organizer',
        )
        found: list[tuple[str, str]] = []
        seen_urls: set[str] = set()
        for query in query_variants:
            for search_url, params in (
                ("https://html.duckduckgo.com/html/", {"q": query}),
                ("https://duckduckgo.com/html/", {"q": query}),
            ):
                try:
                    response = requests.get(
                        search_url,
                        params=params,
                        timeout=10,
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
                for source, url in self._extract_internal_people_pages_from_search_results(
                    response.text,
                    domain=domain,
                ):
                    if url in seen_urls:
                        continue
                    seen_urls.add(url)
                    found.append((source, url))
                    if len(found) >= 4:
                        cache[cache_key] = found
                        return found
                if found:
                    break
        cache[cache_key] = found
        return found

    def _extract_internal_people_pages_from_search_results(
        self,
        html: str,
        *,
        domain: str,
    ) -> list[tuple[str, str]]:
        """Extract explicit team/about/contact result URLs on the official domain."""
        soup = BeautifulSoup(html, "html.parser")
        results: list[tuple[str, str]] = []
        seen: set[str] = set()
        keyword_map = {
            "team": "team page",
            "about": "about page",
            "over-ons": "about page",
            "management": "team page",
            "leadership": "team page",
            "marketing": "team page",
            "communicatie": "team page",
            "communications": "team page",
            "contact": "contact page",
            "pers": "media page",
            "press": "media page",
        }
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            candidate = self._normalize_search_result_url(href, f"https://{domain}")
            candidate_domain = self._extract_domain(candidate)
            if not candidate or candidate_domain != domain:
                continue
            lowered = candidate.lower()
            if any(token in lowered for token in ("linkedin.com", "facebook.com", "instagram.com", "twitter.com", "x.com")):
                continue
            label = None
            for token, source in keyword_map.items():
                if token in lowered:
                    label = source
                    break
            if not label or candidate in seen:
                continue
            seen.add(candidate)
            results.append((label, candidate))
        return results

    def _extract_search_result_website(self, html: str, base_url: str) -> Optional[str]:
        """Extract the first plausible official website from a search result page."""
        soup = BeautifulSoup(html, "html.parser")
        for anchor in soup.select("a[href]"):
            href = anchor.get("href", "").strip()
            if not href:
                continue
            candidate = self._normalize_search_result_url(href, base_url)
            domain = self._extract_domain(candidate)
            if not candidate or not domain:
                continue
            if self._is_aggregator_domain(domain) or self._is_social_domain(domain):
                continue
            return candidate
        return None

    def _normalize_search_result_url(self, href: str, base_url: str) -> Optional[str]:
        """Normalize direct and redirect-style search result URLs."""
        absolute_url = urljoin(base_url or "", href)
        parsed = urlparse(absolute_url)
        if parsed.netloc.endswith("duckduckgo.com"):
            query_match = re.search(r"[?&]uddg=([^&]+)", absolute_url)
            if query_match:
                return requests.utils.unquote(query_match.group(1))
        return absolute_url if absolute_url.startswith("http") else None

    def _extract_mailto_contacts(
        self,
        soup: BeautifulSoup,
        lead: LeadCandidate,
        source: str,
        page_url: str,
        fallback_phone: Optional[str],
    ) -> list[ContactInsight]:
        """Extract richer contacts from explicit mailto links and their surrounding context."""
        contacts: list[ContactInsight] = []
        page_domain = self._extract_domain(page_url)
        if page_domain and self._is_social_domain(page_domain):
            return contacts
        for anchor in soup.select("a[href^='mailto:']"):
            href = anchor.get("href", "").replace("mailto:", "").strip()
            email = self._clean_email_candidate(href)
            if not email:
                continue
            anchor_text = anchor.get_text(" ", strip=True)
            surrounding = self._surrounding_text(anchor)
            combined_context = " ".join(part for part in (anchor_text, surrounding) if part).strip()
            full_name = self._name_from_context(combined_context) or self._name_from_email(email)
            role = self._role_from_context(combined_context) or self._role_from_email(email, source)
            contacts.append(
                ContactInsight(
                    full_name=self._name_from_context(combined_context),
                    role=role,
                    company=lead.organization_name,
                    email=email,
                    phone=fallback_phone,
                    source=source,
                    source_type=self._source_type_for_label(source),
                    confidence_label="medium",
                    verification_notes=f"Mailto-contact gevonden op {page_url}.",
                    notes="Afgeleid uit expliciete contactlink en directe pagina-context.",
                    source_confirmations=1,
                    is_generic_inbox=self._is_generic_email(email),
                )
            )
        return contacts

    def _extract_named_role_contacts(
        self,
        soup: BeautifulSoup,
        lead: LeadCandidate,
        source: str,
        page_url: str,
    ) -> list[ContactInsight]:
        """Extract name + role pairs from team/about pages and add LinkedIn search fallback."""
        if source not in {"team page", "about page", "organizer page", "contact page"}:
            return []
        contacts: list[ContactInsight] = []
        raw_lines = [line.strip() for line in soup.get_text("\n", strip=True).splitlines() if line.strip()]
        seen_pairs: set[tuple[str, str]] = set()
        for index, line in enumerate(raw_lines[:-1]):
            candidate_name = self._name_from_context(line)
            if not candidate_name:
                continue
            role_line = raw_lines[index + 1]
            if len(role_line) > 80 or len(role_line.split()) > 6:
                continue
            if any(token in role_line for token in (".", "!", "?", ":", ";")):
                continue
            inferred_role = self._role_from_context(role_line)
            if not inferred_role and self._role_relevance_score(role_line) <= 0.45:
                continue
            role = inferred_role or role_line
            pair_key = (candidate_name.lower(), role.lower())
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            discovered_email = self._search_verified_email_for_person(
                full_name=candidate_name,
                organization_name=lead.organization_name,
                website=lead.organization_website,
                source_url=lead.source_url,
            )
            contacts.append(
                ContactInsight(
                    full_name=candidate_name,
                    role=role,
                    company=lead.organization_name,
                    email=discovered_email,
                    linkedin_url=self._linkedin_search_url(candidate_name, lead.organization_name),
                    source=source,
                    source_type=self._source_type_for_label(source),
                    confidence_label="medium",
                    verification_notes=f"Naam en functie gevonden op {page_url}.",
                    notes=(
                        "Naam/functie afgeleid uit team- of about-pagina; "
                        + (
                            "publiek e-mailadres expliciet teruggevonden via webzoekresultaat."
                            if discovered_email
                            else "LinkedIn-zoekingang toegevoegd voor handmatige validatie."
                        )
                    ),
                    source_confirmations=3 if discovered_email else 2,
                    is_generic_inbox=self._is_generic_email(discovered_email),
                )
            )
        return contacts

    def _search_verified_email_for_person(
        self,
        *,
        full_name: Optional[str],
        organization_name: Optional[str],
        website: Optional[str],
        source_url: Optional[str],
    ) -> Optional[str]:
        """Find only explicitly published emails for a real named contact."""
        if not full_name:
            return None
        cache = getattr(self, "_person_email_search_cache", None)
        if cache is None:
            cache = {}
            self._person_email_search_cache = cache
        cache_key = "::".join(
            [
                (full_name or "").strip().lower(),
                (organization_name or "").strip().lower(),
                (website or "").strip().lower(),
            ]
        )
        if cache_key in cache:
            return cache[cache_key]

        query_parts = [full_name]
        if organization_name:
            query_parts.append(organization_name)
        query_parts.append("email")
        query = " ".join(part for part in query_parts if part).strip()
        if not query:
            cache[cache_key] = None
            return None

        allowed_domains = {
            domain
            for domain in [
                self._extract_non_aggregator_domain(website),
                self._extract_non_aggregator_domain(source_url),
            ]
            if domain
        }
        name_tokens = [token.lower() for token in re.findall(r"[a-zA-ZÀ-ÖØ-öø-ÿ]{2,}", full_name)]
        search_urls = (
            ("https://html.duckduckgo.com/html/", {"q": query}),
            ("https://duckduckgo.com/html/", {"q": query}),
        )
        for search_url, params in search_urls:
            try:
                response = requests.get(
                    search_url,
                    params=params,
                    timeout=10,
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
            email = self._extract_verified_email_from_search_results(
                response.text,
                name_tokens=name_tokens,
                allowed_domains=allowed_domains,
            )
            if email:
                cache[cache_key] = email
                return email

        cache[cache_key] = None
        return None

    def _extract_verified_email_from_search_results(
        self,
        html: str,
        *,
        name_tokens: list[str],
        allowed_domains: set[str],
    ) -> Optional[str]:
        """Accept only explicit, domain-matching person emails from search results."""
        if not html:
            return None
        soup = BeautifulSoup(html, "html.parser")
        candidates = set(self._extract_emails(soup.get_text("\n", strip=True)))
        for email in sorted(candidates):
            if self._is_generic_email(email):
                continue
            email_domain = email.split("@", 1)[-1].lower().replace("www.", "")
            if allowed_domains and not any(
                email_domain == domain or email_domain.endswith("." + domain) or domain.endswith("." + email_domain)
                for domain in allowed_domains
            ):
                continue
            local_part = email.split("@", 1)[0].lower()
            if not any(token in local_part for token in name_tokens[:3]):
                continue
            return email
        return None

    def _extract_structured_contacts(
        self,
        soup: BeautifulSoup,
        tier: str,
        lead: LeadCandidate,
    ) -> list[ContactInsight]:
        """Extract contacts from structured tier sections."""
        contacts: list[ContactInsight] = []
        for card in soup.select(f'[data-source-tier="{tier}"] [data-contact-card]'):
            source_container = card.find_parent(attrs={"data-source-type": True})
            source_key = source_container.get("data-source-type", "") if source_container else ""
            source_label = self.TIER_SOURCE_MAP.get(tier, {}).get(source_key, source_key.replace("-", " "))
            role = card.get("data-role") or self._text_or_none(card.select_one(".contact-role"))
            email = self._extract_email(card.get_text(" ", strip=True))
            phone = self._extract_phone(card.get_text(" ", strip=True))
            contacts.append(
                ContactInsight(
                    full_name=self._text_or_none(card.select_one(".contact-name")),
                    role=role,
                    company=lead.organization_name,
                    email=email,
                    phone=phone,
                    linkedin_url=card.get("data-linkedin"),
                    source=source_label,
                    source_type=tier,
                    confidence_label="medium",
                    verification_notes=f"Extracted from {source_label}.",
                    notes=f"Tiered research hit on {source_label}.",
                    source_confirmations=1,
                    is_generic_inbox=self._is_generic_email(email),
                )
            )
        return contacts

    def _extract_generic_page_contacts(self, soup: BeautifulSoup, lead: LeadCandidate) -> list[ContactInsight]:
        """Extract generic page-level contact details only as fallback candidates."""
        contacts: list[ContactInsight] = []
        for section in soup.select(".contact-page, [data-source-type='contact-page']"):
            section_text = section.get_text(" ", strip=True)
            for email in self._extract_emails(section_text):
                contacts.append(
                    ContactInsight(
                        full_name=None,
                        role="General contact",
                        company=lead.organization_name,
                        email=email,
                        phone=self._extract_phone(section_text),
                        source="contact page",
                        source_type="tier1",
                        confidence_label="low",
                        verification_notes="Generic contact extracted from contact page.",
                        notes="Use only if no named marketing or event contact is available.",
                        source_confirmations=1,
                        is_generic_inbox=self._is_generic_email(email),
                    )
                )
        return contacts

    def _merge_duplicate_candidates(self, candidates: list[ContactInsight]) -> list[ContactInsight]:
        """Merge contacts that appear across multiple sources."""
        merged: dict[tuple[str, str, str], ContactInsight] = {}

        for candidate in candidates:
            email_key = (candidate.email or "").strip().lower()
            linkedin_key = (candidate.linkedin_url or "").strip().lower()
            name_key = (candidate.full_name or "").strip().lower()
            role_key = (candidate.role or "").strip().lower()
            if email_key:
                key = ("email", email_key, "")
            elif linkedin_key:
                key = ("linkedin", linkedin_key, "")
            else:
                key = (name_key, role_key, "")
            if key in merged:
                existing = merged[key]
                existing.source_confirmations += 1
                existing.confidence_score = max(existing.confidence_score, candidate.confidence_score)
                if not existing.full_name and candidate.full_name:
                    existing.full_name = candidate.full_name
                existing_default_role = self._role_from_source(existing.source or "")
                candidate_default_role = self._role_from_source(candidate.source or "")
                existing_is_default = existing.role == existing_default_role
                candidate_is_default = candidate.role == candidate_default_role
                if (
                    existing_is_default
                    and candidate.role
                    and not candidate_is_default
                ) or (
                    existing_is_default == candidate_is_default
                    and self._role_relevance_score(candidate.role) > self._role_relevance_score(existing.role)
                ):
                    existing.role = candidate.role
                if existing.verification_notes and candidate.verification_notes:
                    existing.verification_notes = (
                        f"{existing.verification_notes} Also confirmed via {candidate.source}."
                    )
                elif candidate.verification_notes:
                    existing.verification_notes = candidate.verification_notes
                if not existing.linkedin_url:
                    existing.linkedin_url = candidate.linkedin_url
                if not existing.phone:
                    existing.phone = candidate.phone
                if not existing.source:
                    existing.source = candidate.source
                existing.is_generic_inbox = existing.is_generic_inbox and candidate.is_generic_inbox
            else:
                merged[key] = candidate

        return list(merged.values())

    def _rank_contacts(self, candidates: list[ContactInsight], lead: LeadCandidate) -> list[ContactInsight]:
        """Rank contacts using relevance, reliability and directness."""
        ranked = []
        for candidate in candidates:
            role_score = self._role_relevance_score(candidate.role)
            directness_score = self._directness_score(candidate.email)
            source_score = self.SOURCE_RELIABILITY.get(candidate.source or "", 0.55)
            domain_score = self._email_domain_match_score(
                candidate.email,
                lead.organization_website,
                lead.source_url,
            )
            confirmation_bonus = min((candidate.source_confirmations - 1) * 0.08, 0.2)
            channel_bonus = self._channel_confidence_bonus(candidate)
            niche_bonus = self._niche_contact_bonus(candidate, lead)
            personal_email_bonus = self._personal_email_bonus(candidate)
            named_contact_bonus = self._named_contact_bonus(candidate)
            functional_mailbox_penalty = self._functional_mailbox_penalty(candidate)
            domain_penalty = self._suspicious_domain_penalty(
                candidate.email,
                lead.organization_website,
                lead.source_url,
            )

            relevance_score = min(
                role_score * 0.42
                + directness_score * 0.2
                + source_score * 0.18
                + domain_score * 0.15
                + niche_bonus
                + personal_email_bonus,
                1.0,
            )
            relevance_score = min(relevance_score + named_contact_bonus, 1.0)
            confidence_score = min(
                source_score * 0.5
                + domain_score * 0.2
                + confirmation_bonus
                + directness_score * 0.1
                + channel_bonus,
                1.0,
            )
            relevance_score = max(relevance_score - domain_penalty - functional_mailbox_penalty, 0.0)
            confidence_score = max(confidence_score - domain_penalty - functional_mailbox_penalty, 0.0)

            candidate.relevance_score = round(relevance_score, 3)
            candidate.confidence_score = round(confidence_score, 3)
            candidate.confidence_label = self._confidence_label(candidate.confidence_score)
            ranked.append(candidate)

        ranked.sort(
            key=lambda contact: (
                1 if self._has_preferred_email(contact) else 0,
                1 if self._is_allowed_primary(contact) else 0,
                contact.relevance_score,
                contact.confidence_score,
                contact.source_confirmations,
            ),
            reverse=True,
        )
        return ranked

    def _niche_contact_bonus(self, contact: ContactInsight, lead: LeadCandidate) -> float:
        """Reward role/niche combinations that are especially practical for outreach."""
        role = (contact.role or "").lower()
        niche = (lead.niche or "").lower()
        event_type = (lead.event_type or "").lower()
        if any(token in event_type for token in ("festival",)) and any(
            token in role for token in ("marketing", "partnership", "event manager", "producer", "communications")
        ):
            return 0.07
        if any(token in niche for token in ("horeca", "hospitality", "venue", "locatie")) and any(
            token in role for token in ("marketing", "event", "commercial", "owner", "founder", "producer")
        ):
            return 0.06
        if any(token in event_type for token in ("congress", "conference", "summit", "beurs", "trade show", "corporate event", "business event")) and any(
            token in role for token in ("marketing", "communications", "event", "commercial", "partnership")
        ):
            return 0.06
        if any(token in niche for token in ("retail", "beauty", "wellness")) and any(
            token in role for token in ("marketing", "brand", "content", "owner", "founder")
        ):
            return 0.05
        if any(token in event_type for token in ("festival", "congress", "summit", "beurs")) and any(
            token in role for token in ("partnership", "event", "communications", "marketing")
        ):
            return 0.04
        return 0.0

    def _personal_email_bonus(self, contact: ContactInsight) -> float:
        """Reward named direct e-mail contacts over generic or channel-only contacts."""
        if self._has_preferred_email(contact) and contact.full_name:
            return 0.08
        if self._has_preferred_email(contact):
            return 0.05
        return 0.0

    def _named_contact_bonus(self, contact: ContactInsight) -> float:
        """Reward contacts that have a plausible person name."""
        return 0.08 if contact.full_name else 0.0

    def _functional_mailbox_penalty(self, contact: ContactInsight) -> float:
        """Push role-based shared inboxes below named contacts when possible."""
        if not contact.email or contact.full_name:
            return 0.0
        local_part = contact.email.split("@", 1)[0].lower()
        functional_tokens = (
            "events",
            "event",
            "marketing",
            "media",
            "press",
            "comms",
            "communications",
            "partners",
            "partnerships",
        )
        return 0.12 if any(token == local_part for token in functional_tokens) else 0.0

    def _select_fallback_contact(self, contacts: list[ContactInsight]) -> Optional[ContactInsight]:
        """Select the best fallback, allowing generic inboxes."""
        fallback_priority = {
            "management": 0,
            "directie": 1,
            "marketing": 2,
            "events": 3,
            "event": 4,
            "partnerships": 5,
            "partners": 6,
            "zakelijk": 7,
            "business": 8,
            "sales": 9,
            "info": 10,
            "contact": 11,
        }
        generic_contacts = [contact for contact in contacts if contact.is_generic_inbox]
        generic_contacts.sort(
            key=lambda item: (
                fallback_priority.get((item.email or "").split("@", 1)[0].lower(), 99),
                -self._role_relevance_score(item.role),
                -(item.confidence_score or 0.0),
            )
        )
        if generic_contacts:
            return generic_contacts[0]
        return contacts[-1] if contacts else None

    def _fallback_candidates(self, lead: LeadCandidate) -> list[ContactInsight]:
        """Do not invent emails or contacts when no explicit source evidence exists."""
        return []

    def _build_contact_research_summary(self, lead: LeadCandidate) -> str:
        """Vat samen hoe de contactselectie tot stand kwam."""
        candidate_count = len(lead.contacts)
        primary = lead.primary_contact.role if lead.primary_contact and lead.primary_contact.role else "geen direct verifieerbare primaire rol"
        fallback = (
            "generieke fallback beschikbaar"
            if lead.fallback_contact and lead.fallback_contact.is_generic_inbox
            else "geen generieke fallback gebruikt"
        )
        channel_status = (
            "Er is minimaal één direct outreachkanaal gevonden."
            if lead.primary_contact and self._has_direct_outreach_channel(lead.primary_contact)
            else "Er is nog geen direct outreachkanaal geverifieerd; handmatige research blijft nodig."
        )
        return (
            f"{candidate_count} contactkandidaten onderzocht. "
            f"De primaire contactselectie is gebaseerd op rolrelevantie, directheid, bronbetrouwbaarheid en domeinmatch. "
            f"Primaire rol: {primary}. {channel_status} {fallback}."
        )

    def _role_relevance_score(self, role: Optional[str]) -> float:
        """Score a role against the outreach priority list."""
        normalized = (role or "").strip().lower()
        for target_role, score in self.PRIORITY_ROLES.items():
            if target_role in normalized:
                return score
        if "marketing" in normalized or "event" in normalized or "communications" in normalized or "operations" in normalized:
            return 0.75
        if "founder" in normalized or "owner" in normalized or "director" in normalized or "commercial" in normalized:
            return 0.74
        if "partnership" in normalized or "brand" in normalized:
            return 0.72
        return 0.4

    def _directness_score(self, email: Optional[str]) -> float:
        """Prefer direct personal emails over generic inboxes."""
        if not email:
            return 0.2
        if self._is_generic_email(email):
            return 0.2
        if not self._is_sales_relevant_email(email):
            return 0.1
        return 1.0

    def _email_domain_match_score(
        self,
        email: Optional[str],
        website: Optional[str],
        source_url: Optional[str] = None,
    ) -> float:
        """Score whether the email domain matches the organizer or source domain."""
        if not email:
            return 0.4
        email_domain = email.split("@")[-1].lower().replace("www.", "")
        allowed_domains = {
            domain
            for domain in [
                self._extract_domain(website),
                self._extract_non_aggregator_domain(source_url),
            ]
            if domain
        }
        if not allowed_domains:
            return 0.4
        if any(
            email_domain == domain or email_domain.endswith("." + domain) or domain.endswith("." + email_domain)
            for domain in allowed_domains
        ):
            return 1.0
        return 0.25

    def _suspicious_domain_penalty(
        self,
        email: Optional[str],
        website: Optional[str],
        source_url: Optional[str] = None,
    ) -> float:
        """Penalize contacts whose email domain clearly does not belong to the organization or source."""
        if not email:
            return 0.0
        email_domain = email.split("@")[-1].lower().replace("www.", "")
        allowed_domains = {
            domain
            for domain in [
                self._extract_domain(website),
                self._extract_non_aggregator_domain(source_url),
            ]
            if domain
        }
        if not allowed_domains:
            return 0.0
        if any(
            email_domain == domain or email_domain.endswith("." + domain) or domain.endswith("." + email_domain)
            for domain in allowed_domains
        ):
            return 0.0
        return 0.45

    def _is_allowed_primary(self, contact: ContactInsight) -> bool:
        """Block generic inboxes from becoming primary or secondary automatically."""
        return (
            not contact.is_generic_inbox
            and bool(contact.email)
            and self._is_sales_relevant_email(contact.email)
            and self._has_direct_outreach_channel(contact)
        )

    def _is_primary_candidate(self, contact: ContactInsight, lead: LeadCandidate) -> bool:
        """Require a stronger quality bar for the actual primary outreach contact."""
        if not self._is_allowed_primary(contact):
            if (
                contact.linkedin_url
                and not contact.email
                and self._role_relevance_score(contact.role) >= 0.84
                and contact.confidence_score >= 0.6
            ):
                return True
            return False
        domain_penalty = self._suspicious_domain_penalty(contact.email, lead.organization_website, lead.source_url)
        if domain_penalty > 0:
            return False
        if contact.full_name:
            return True
        return self._role_relevance_score(contact.role) >= 0.84

    def _has_direct_outreach_channel(self, contact: ContactInsight) -> bool:
        """Return whether a contact has at least one usable direct outreach channel."""
        if contact.email and not contact.is_generic_inbox:
            return True
        return bool(contact.linkedin_url or contact.phone)

    def _has_preferred_email(self, contact: ContactInsight) -> bool:
        """Return whether a contact has a personal, non-generic e-mail address."""
        return bool(contact.email and not contact.is_generic_inbox and self._is_sales_relevant_email(contact.email))

    def _is_generic_email(self, email: Optional[str]) -> bool:
        """Return whether an email address is a generic inbox."""
        if not email:
            return False
        normalized = email.strip().lower()
        return normalized.startswith(self.GENERIC_INBOX_PREFIXES)

    def _is_sales_relevant_email(self, email: Optional[str]) -> bool:
        """Return whether an e-mail is relevant enough for outbound use."""
        if not email:
            return False
        local_part = email.split("@", 1)[0].lower()
        blocked_tokens = (
            "apply",
            "jobs",
            "career",
            "vacature",
            "vriend",
            "friend",
            "recept",
            "service",
            "parking",
            "factuur",
            "facturen",
            "invoice",
            "billing",
            "accounts",
            "finance",
            "privacy",
            "legal",
            "webmaster",
            "noreply",
            "no-reply",
        )
        return not any(token in local_part for token in blocked_tokens)

    def _confidence_label(self, score: float) -> str:
        """Map a confidence score to a label."""
        if score >= 0.8:
            return "high"
        if score >= 0.6:
            return "medium"
        return "low"

    def _extract_email(self, text: str) -> Optional[str]:
        """Return the first email address found in text."""
        match = self.EMAIL_PATTERN.search(text)
        return match.group(0) if match else None

    def _extract_emails(self, text: str) -> list[str]:
        """Return all email addresses found in text."""
        candidates = [self._clean_email_candidate(match) for match in self.EMAIL_PATTERN.findall(text)]
        return [candidate for candidate in candidates if candidate]

    def _extract_phone(self, text: str) -> Optional[str]:
        """Return the first phone number found in text."""
        match = self.PHONE_PATTERN.search(text)
        return match.group(1).strip() if match else None

    def _text_or_none(self, node) -> Optional[str]:
        """Return stripped text if a node is present."""
        return node.get_text(strip=True) if node else None

    def _fallback_email_for_website(self, website: Optional[str]) -> Optional[str]:
        """Build a conservative generic inbox based on the organization's domain."""
        candidates = self._fallback_email_candidates_for_website(website)
        return candidates[0][1] if candidates else None

    def _fallback_email_candidates_for_website(self, website: Optional[str]) -> list[tuple[str, str]]:
        """Build ordered management/marketing/event fallbacks for a domain."""
        domain = self._extract_domain(website)
        if not domain:
            return []
        local_parts = (
            "management",
            "directie",
            "marketing",
            "events",
            "event",
            "partnerships",
            "partners",
            "zakelijk",
            "business",
            "sales",
            "info",
            "contact",
        )
        return [(local_part, f"{local_part}@{domain}") for local_part in local_parts]

    def _extract_domain(self, website: Optional[str]) -> Optional[str]:
        """Return the normalized domain for a website URL."""
        if not website:
            return None
        parsed = urlparse(website if "://" in website else f"https://{website}")
        domain = (parsed.netloc or parsed.path).lower().strip()
        if not domain:
            return None
        domain = domain.replace("www.", "")
        if "/" in domain or "." not in domain or " " in domain:
            return None
        return domain

    def _extract_non_aggregator_domain(self, website: Optional[str]) -> Optional[str]:
        """Return a domain only if it is not one of the known agenda/aggregator hosts."""
        domain = self._extract_domain(website)
        if not domain or self._is_aggregator_domain(domain) or self._is_social_domain(domain):
            return None
        return domain

    def _is_aggregator_domain(self, domain: str) -> bool:
        """Detect public agenda and aggregator hosts that should not count as organizer domains."""
        normalized = domain.lower().replace("www.", "")
        return any(normalized == item or normalized.endswith("." + item) for item in self.AGGREGATOR_DOMAINS)

    def _is_social_domain(self, domain: str) -> bool:
        """Detect social/profile hosts that should not count as official websites."""
        normalized = domain.lower().replace("www.", "")
        return any(normalized == item or normalized.endswith("." + item) for item in self.SOCIAL_DOMAINS)

    def _normalize_url(self, url: str) -> Optional[str]:
        """Normalize a possibly relative or protocol-less URL."""
        if not url:
            return None
        if "://" not in url:
            return f"https://{url}"
        return url

    def _root_url_for_website(self, website: Optional[str]) -> Optional[str]:
        """Return the root URL for a website so footer/contact links remain discoverable."""
        if not website:
            return None
        parsed = urlparse(website if "://" in website else f"https://{website}")
        if not parsed.netloc:
            return None
        return f"{parsed.scheme or 'https'}://{parsed.netloc}"

    def _role_from_email(self, email: str, source: str) -> str:
        """Infer a contact role from an email address."""
        local_part = email.split("@", 1)[0].lower()
        if any(token in local_part for token in ("service", "factuur", "invoice", "billing", "privacy", "legal")):
            return "General contact"
        if "marketing" in local_part:
            return "Marketing Manager"
        if "founder" in local_part or "owner" in local_part:
            return "Founder"
        if "content" in local_part:
            return "Content Manager"
        if "creative" in local_part:
            return "Creative Director"
        if "producer" in local_part or "productie" in local_part:
            return "Producer"
        if "director" in local_part or "directie" in local_part:
            return "Managing Director"
        if "sales" in local_part or "commercial" in local_part:
            return "Commercial Manager"
        if "press" in local_part or "media" in local_part or "communication" in local_part or "comms" in local_part:
            return "Communications Manager"
        if "event" in local_part:
            return "Event Manager"
        if "partner" in local_part:
            return "Partnerships Manager"
        if any(local_part.startswith(prefix.rstrip("@")) for prefix in ("info@", "contact@", "hello@")):
            return "General contact"
        return self._role_from_source(source)

    def _role_from_source(self, source: str) -> str:
        """Infer a conservative role label from a source type."""
        if source in {"team page", "about page"}:
            return "Marketing Manager"
        if source == "media page":
            return "Communications Manager"
        if source in {"partner page", "sponsor page"}:
            return "Partnerships Manager"
        if source == "organizer page":
            return "Event Manager"
        if source in {"linkedin company page", "linkedin employee profile"}:
            return "Marketing Manager"
        return "Head of Marketing"

    def _role_from_social_source(self, source: str) -> str:
        """Infer a slightly more direct role for social-based leads."""
        if source == "linkedin employee profile":
            return "Marketing Manager"
        return self._role_from_source(source)

    def _source_type_for_label(self, source: str) -> str:
        """Map a human-readable source label back to a tier."""
        if source in self.SOURCE_RELIABILITY:
            if source in self.TIER_SOURCE_MAP["tier1"].values():
                return "tier1"
            if source in self.TIER_SOURCE_MAP["tier2"].values():
                return "tier2"
            if source in self.TIER_SOURCE_MAP["tier3"].values():
                return "tier3"
        return "tier1"

    def _name_from_email(self, email: Optional[str]) -> Optional[str]:
        """Infer a plausible contact name from a direct email address."""
        if not email or self._is_generic_email(email):
            return None
        local_part = email.split("@", 1)[0]
        blocked_tokens = {
            "events",
            "event",
            "marketing",
            "media",
            "press",
            "partners",
            "partnerships",
            "sales",
            "business",
            "zakelijk",
            "boekingen",
            "booking",
            "comms",
            "communications",
            "team",
            "info",
            "contact",
            "hello",
            "service",
            "finance",
            "billing",
            "facturen",
        }
        if local_part.lower() in blocked_tokens:
            return None
        if re.search(r"\d", local_part):
            return None
        pieces = [piece for piece in re.split(r"[._-]+", local_part) if piece]
        if len(pieces) < 2:
            return None
        return " ".join(piece.capitalize() for piece in pieces[:4])

    def _context_for_email(self, text: str, email: str) -> Optional[str]:
        """Extract a short line or sentence around an email address."""
        if not text or not email:
            return None
        for line in text.splitlines():
            cleaned = line.strip()
            if email in cleaned:
                return cleaned
        match = re.search(rf"([^.:\n]{{0,120}}{re.escape(email)}[^.\n]{{0,120}})", text, flags=re.IGNORECASE)
        if match:
            return match.group(1).strip()
        return None

    def _name_from_context(self, context: Optional[str]) -> Optional[str]:
        """Infer a plausible Dutch/English full name from surrounding context."""
        if not context:
            return None
        normalized = re.sub(
            r"\b(mail|email|e-mail|perscontact|marketing|events|event|contact|voor|media|press|partnerships?|director|directeur|manager|head|team)\b[:\s-]*",
            " ",
            context,
            flags=re.IGNORECASE,
        )
        normalized = re.sub(r"\s+", " ", normalized).strip()
        match = re.search(
            r"\b([A-ZÀ-ÖØ-Ý][A-Za-zÀ-ÖØ-öø-ÿ'’-]+(?:\s+(?:(?:van|de|den|der|ter|ten|het|op|aan)\s+){0,2}[A-ZÀ-ÖØ-Ý][A-Za-zÀ-ÖØ-öø-ÿ'’-]+){1,3})\b",
            normalized,
        )
        if match:
            candidate = match.group(1).strip()
            if any(label in candidate for label in ("Voor ", "Contact ", "Mail ")):
                return None
            candidate_words = candidate.split()
            if candidate_words and candidate_words[0].lower() in {"mail", "email", "contact"}:
                candidate = " ".join(candidate_words[1:])
                candidate_words = candidate.split()
            deduped_words: list[str] = []
            for word in candidate_words:
                if deduped_words and deduped_words[-1].lower() == word.lower():
                    continue
                deduped_words.append(word)
            if len(deduped_words) >= 3 and deduped_words[0].lower() == deduped_words[-1].lower():
                deduped_words = deduped_words[:-1]
            candidate = " ".join(deduped_words)
            if len(candidate.split()) < 2:
                return None
            lowered_candidate = candidate.lower()
            if any(token in lowered_candidate for token in self.NON_PERSON_NAME_TOKENS):
                return None
            if any(phrase in lowered_candidate for phrase in self.NON_PERSON_PHRASES):
                return None
            if not self._looks_like_person_name(candidate):
                return None
            return candidate
        return None

    def _looks_like_person_name(self, candidate: str) -> bool:
        """Reject obvious organization or location labels that look name-like."""
        words = [word for word in candidate.split() if word]
        if len(words) < 2 or len(words) > 4:
            return False
        blocked_words = {
            "het",
            "the",
            "stichting",
            "museum",
            "theater",
            "hall",
            "festival",
            "city",
            "events",
            "event",
            "congres",
            "conference",
        }
        if any(word.lower() in blocked_words for word in words):
            return False
        uppercase_words = [word for word in words if len(word) > 1 and word.isupper()]
        if len(uppercase_words) >= 2:
            return False
        if any(any(char.isdigit() for char in word) for word in words):
            return False
        return True

    def _role_from_context(self, context: Optional[str]) -> Optional[str]:
        """Infer a more precise role from nearby descriptive text."""
        if not context:
            return None
        lowered = context.lower()
        mapping = {
            "head of marketing": "Head of Marketing",
            "marketing manager": "Marketing Manager",
            "marketing lead": "Marketing Lead",
            "event manager": "Event Manager",
            "head of events": "Head of Events",
            "producer": "Producer",
            "communications manager": "Communications Manager",
            "head of communications": "Head of Communications",
            "brand manager": "Brand Manager",
            "content manager": "Content Manager",
            "creative director": "Creative Director",
            "partnerships manager": "Partnerships Manager",
            "commercial manager": "Commercial Manager",
            "founder": "Founder",
            "owner": "Owner",
            "director": "Managing Director",
            "perscontact": "Communications Manager",
            "marketing": "Marketing Manager",
            "events": "Event Manager",
            "partnership": "Partnerships Manager",
            "press": "Communications Manager",
            "media": "Communications Manager",
        }
        for keyword, role in mapping.items():
            if keyword in lowered:
                return role
        return None

    def _name_from_linkedin_url(self, url: Optional[str]) -> Optional[str]:
        """Infer a plausible full name from a LinkedIn profile URL."""
        if not url:
            return None
        lowered = url.lower()
        if "/in/" not in lowered and "/pub/" not in lowered:
            return None
        path = urlparse(url).path.strip("/")
        if not path:
            return None
        slug = path.split("/")[-1]
        slug = re.sub(r"-\d+$", "", slug)
        pieces = [piece for piece in re.split(r"[-_]+", slug) if piece and piece.isalpha()]
        if len(pieces) < 2:
            return None
        return " ".join(piece.capitalize() for piece in pieces[:4])

    def _linkedin_search_url(self, full_name: Optional[str], organization_name: Optional[str]) -> Optional[str]:
        """Build a LinkedIn people-search URL when no direct profile URL is known yet."""
        if not full_name:
            return None
        query = " ".join(part for part in [full_name, organization_name] if part).strip()
        if not query:
            return None
        return f"https://www.linkedin.com/search/results/people/?keywords={quote_plus(query)}"

    def _clean_email_candidate(self, value: Optional[str]) -> Optional[str]:
        """Clean and validate a possible email candidate."""
        if not value:
            return None
        candidate = value.strip().strip(".,;:()[]<>\"'")
        if "?" in candidate:
            candidate = candidate.split("?", 1)[0]
        if "&" in candidate:
            candidate = candidate.split("&", 1)[0]
        if not candidate or "@" not in candidate or "." not in candidate.split("@")[-1]:
            return None
        if any(ord(char) > 127 for char in candidate):
            return None
        return candidate

    def _channel_confidence_bonus(self, contact: ContactInsight) -> float:
        """Reward contacts that expose a directly usable outreach channel."""
        if contact.email and not contact.is_generic_inbox:
            return 0.08
        if contact.linkedin_url and contact.full_name:
            return 0.08
        if contact.linkedin_url:
            return 0.05
        if contact.phone:
            return 0.03
        return 0.0

    def _extract_schema_contacts(
        self,
        soup: BeautifulSoup,
        lead: LeadCandidate,
        source: str,
        page_url: str,
        fallback_phone: Optional[str],
    ) -> list[ContactInsight]:
        """Extract named contacts from JSON-LD schema blocks when available."""
        contacts: list[ContactInsight] = []
        for script in soup.select("script[type='application/ld+json']"):
            raw_payload = script.string or script.get_text(strip=True)
            if not raw_payload:
                continue
            try:
                payload = json.loads(raw_payload)
            except json.JSONDecodeError:
                continue
            for item in self._walk_schema_nodes(payload):
                item_type = str(item.get("@type", "")).lower()
                if "person" in item_type:
                    email = self._clean_email_candidate(item.get("email"))
                    phone = self._clean_email_candidate(item.get("telephone")) if False else (item.get("telephone") or fallback_phone)
                    name = item.get("name")
                    role = item.get("jobTitle") or item.get("description") or self._role_from_source(source)
                    if not name and not email:
                        continue
                    contacts.append(
                        ContactInsight(
                            full_name=name,
                            role=role if isinstance(role, str) else self._role_from_source(source),
                            company=lead.organization_name,
                            email=email,
                            phone=phone if isinstance(phone, str) else fallback_phone,
                            linkedin_url=self._schema_same_as_linkedin(item),
                            source=source,
                            source_type=self._source_type_for_label(source),
                            confidence_label="medium",
                            verification_notes=f"Schema contact gevonden op {page_url}.",
                            notes="Afgeleid uit gestructureerde schema-data op de officiële pagina.",
                            source_confirmations=1,
                            is_generic_inbox=self._is_generic_email(email),
                        )
                    )
                if "organization" in item_type or "localbusiness" in item_type:
                    for contact_point in self._schema_values(item, "contactPoint"):
                        email = self._clean_email_candidate(contact_point.get("email")) if isinstance(contact_point, dict) else None
                        phone = contact_point.get("telephone") if isinstance(contact_point, dict) else fallback_phone
                        role = None
                        if isinstance(contact_point, dict):
                            role = contact_point.get("contactType") or contact_point.get("description")
                        if not email and not phone:
                            continue
                        contacts.append(
                            ContactInsight(
                                full_name=None,
                                role=self._role_from_context(role) if isinstance(role, str) else self._role_from_source(source),
                                company=lead.organization_name,
                                email=email,
                                phone=phone if isinstance(phone, str) else fallback_phone,
                                linkedin_url=self._schema_same_as_linkedin(contact_point) if isinstance(contact_point, dict) else None,
                                source=source,
                                source_type=self._source_type_for_label(source),
                                confidence_label="medium",
                                verification_notes=f"Schema contactPoint gevonden op {page_url}.",
                                notes="Afgeleid uit gestructureerde organisatie-data op de officiële pagina.",
                                source_confirmations=1,
                                is_generic_inbox=self._is_generic_email(email),
                            )
                        )
        return contacts

    def _walk_schema_nodes(self, payload: object) -> list[dict]:
        """Flatten JSON-LD payloads to dictionaries that may contain contact signals."""
        nodes: list[dict] = []
        if isinstance(payload, dict):
            nodes.append(payload)
            for key in ("@graph", "itemListElement", "organizer", "performer", "contactPoint", "employee", "member"):
                value = payload.get(key)
                nodes.extend(self._walk_schema_nodes(value))
        elif isinstance(payload, list):
            for item in payload:
                nodes.extend(self._walk_schema_nodes(item))
        return nodes

    def _schema_values(self, payload: dict, key: str) -> list[dict]:
        """Normalize schema values that can be either a dict or a list."""
        value = payload.get(key)
        if isinstance(value, dict):
            return [value]
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
        return []

    def _schema_same_as_linkedin(self, payload: object) -> Optional[str]:
        """Extract a LinkedIn profile from schema sameAs values when present."""
        if not isinstance(payload, dict):
            return None
        same_as = payload.get("sameAs")
        if isinstance(same_as, str) and "linkedin.com" in same_as.lower():
            return same_as
        if isinstance(same_as, list):
            for item in same_as:
                if isinstance(item, str) and "linkedin.com" in item.lower():
                    return item
        return None

    def _surrounding_text(self, node) -> Optional[str]:
        """Extract short nearby text around a node for richer role/name inference."""
        fragments: list[str] = []
        parent = getattr(node, "parent", None)
        if parent is not None:
            parent_text = parent.get_text(" ", strip=True)
            if parent_text:
                fragments.append(parent_text)
        previous = getattr(node, "previous_sibling", None)
        if isinstance(previous, str) and previous.strip():
            fragments.append(previous.strip())
        next_sibling = getattr(node, "next_sibling", None)
        if isinstance(next_sibling, str) and next_sibling.strip():
            fragments.append(next_sibling.strip())
        return " ".join(fragment for fragment in fragments if fragment)[:240] or None

    def _brand_tokens(self, organization_name: Optional[str]) -> list[str]:
        """Extract stable brand tokens from an organization name for external site discovery."""
        if not organization_name:
            return []
        ignored = {"digital", "industries", "software", "group", "events", "solutions", "global"}
        tokens = []
        for token in re.findall(r"[a-zA-Z]{4,}", organization_name.lower()):
            if token in ignored:
                continue
            if token not in tokens:
                tokens.append(token)
        return tokens[:3]
