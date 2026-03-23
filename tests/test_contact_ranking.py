"""Tests for contact intelligence ranking and selection."""

from app.schemas.lead import LeadCandidate
from app.services.contacts.service import ContactIntelligenceService


def test_named_marketing_contact_beats_generic_inbox() -> None:
    """A named, relevant contact should outrank generic inboxes."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Future of Retail Summit 2026",
        event_type="congress",
        organization_name="Retail Leaders Network",
        organization_website="https://retailleaders.example",
        source_url="https://retailleaders.example",
        detail_source_path="data/demo_sources/future-retail-summit.html",
    )

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.role == "Head of Marketing"
    assert enriched.primary_contact.email == "sanne@retailleaders.example"
    assert enriched.primary_contact.is_generic_inbox is False
    assert enriched.fallback_contact is not None
    assert enriched.fallback_contact.email is not None
    assert enriched.fallback_contact.email.endswith("@retailleaders.example")
    assert enriched.contact_research_summary is not None


def test_secondary_contact_is_selected_from_ranked_direct_contacts() -> None:
    """Secondary contact should remain direct and role-relevant when available."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="LaunchPad Mobility Expo",
        event_type="product launch",
        organization_name="LaunchPad Mobility",
        organization_website="https://launchpadmobility.example",
        source_url="https://launchpadmobility.example",
        detail_source_path="data/demo_sources/launchpad-mobility-expo.html",
    )

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.secondary_contact is not None
    assert enriched.primary_contact.is_generic_inbox is False
    assert enriched.secondary_contact.is_generic_inbox is False
    assert enriched.primary_contact.relevance_score >= enriched.secondary_contact.relevance_score
    assert "Primaire rol" in (enriched.contact_research_summary or "")


def test_no_direct_channel_keeps_primary_empty_until_verified() -> None:
    """Zonder expliciet gevonden contact mag er niets gegokt worden."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Corporate Impact Day",
        event_type="corporate event",
        organization_name="Impact Works",
        organization_website="https://impactworks.example",
        source_url="https://impactworks.example",
    )

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is None
    assert enriched.fallback_contact is None
    assert "nog geen direct outreachkanaal" in (enriched.contact_research_summary or "").lower()


def test_fallback_verzint_geen_domeinmailadressen() -> None:
    """De contactlaag mag geen management- of marketingmails gokken op basis van alleen een domein."""
    service = ContactIntelligenceService()

    candidates = service._fallback_candidates(
        LeadCandidate(
            event_name="Zakelijke netwerkavond",
            event_type="business event",
            organization_name="Impact Works",
            organization_website="https://impactworks.example",
            source_url="https://impactworks.example",
        )
    )

    assert candidates == []


def test_live_page_research_extracts_real_contact_channels(monkeypatch) -> None:
    """Live research should extract usable email, phone and LinkedIn signals from website pages."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Live Commerce Summit",
        event_type="summit",
        organization_name="Commerce House",
        organization_website="https://commercehouse.example",
        source_url="https://commercehouse.example/events/live-commerce-summit",
    )

    homepage_html = """
    <html>
      <body>
        <a href="/contact">Contact</a>
        <a href="https://www.linkedin.com/company/commerce-house/">LinkedIn</a>
      </body>
    </html>
    """
    contact_html = """
    <html>
      <body>
        <p>Voor partnerships en events: marketing@commercehouse.example</p>
        <p>Bel ons op +31 20 123 4567</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://commercehouse.example":
            return homepage_html
        if url == "https://commercehouse.example/contact":
            return contact_html
        if url == "https://commercehouse.example/events/live-commerce-summit":
            return homepage_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "marketing@commercehouse.example"
    assert enriched.primary_contact.phone == "+31 20 123 4567"
    assert any(contact.linkedin_url for contact in enriched.contacts)


def test_live_page_research_can_follow_external_organizer_site(monkeypatch) -> None:
    """Research should be able to hop from a platform page to the official organizer site."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="AI Marketing Congres Nederland",
        event_type="congress",
        organization_name="Marketing Leaders NL",
        source_url="https://www.events.nl/evenementenkalender/ai-marketing-congres-nederland",
    )

    platform_html = """
    <html>
      <body>
        <a href="https://marketingleaders.nl">Officiële website</a>
      </body>
    </html>
    """
    organizer_html = """
    <html>
      <body>
        <a href="/contact">Contact</a>
      </body>
    </html>
    """
    contact_html = """
    <html>
      <body>
        <p>Perscontact: nina.bakker@marketingleaders.nl</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://www.events.nl/evenementenkalender/ai-marketing-congres-nederland":
            return platform_html
        if url == "https://marketingleaders.nl":
            return organizer_html
        if url == "https://marketingleaders.nl/contact":
            return contact_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "nina.bakker@marketingleaders.nl"
    assert enriched.primary_contact.full_name is None


def test_live_page_research_can_follow_external_website_button_with_aria_label(monkeypatch) -> None:
    """Een verborgen 'Naar website'-knop op een aggregator moet alsnog naar de officiële site leiden."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Festival TREK Utrecht",
        event_type="festival",
        organization_name="Festival TREK Utrecht",
        source_url="https://evenementen.nl/events/festival-trek-utrecht-8830",
    )

    platform_html = """
    <html>
      <body>
        <a href="https://foodfestivalutrecht.nl" aria-label="Naar website"><span> </span></a>
      </body>
    </html>
    """
    organizer_html = """
    <html>
      <body>
        <a href="/contact">Contact</a>
      </body>
    </html>
    """
    contact_html = """
    <html>
      <body>
        <p>Marketing: nina.bakker@foodfestivalutrecht.nl</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://evenementen.nl/events/festival-trek-utrecht-8830":
            return platform_html
        if url == "https://foodfestivalutrecht.nl":
            return organizer_html
        if url == "https://foodfestivalutrecht.nl/contact":
            return contact_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "nina.bakker@foodfestivalutrecht.nl"


def test_live_page_research_also_fetches_root_domain(monkeypatch) -> None:
    """Deep event microsites should still crawl the domain root for footer contact links."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Realize LIVE",
        event_type="business event",
        organization_name="Siemens Digital Industries Software",
        organization_website="https://events.sw.siemens.com/en-US/realizelive/europe/",
        source_url="https://www.rai.nl/en/calendar/realize-live-2026",
    )

    microsite_html = """
    <html>
      <body>
        <h1>Realize LIVE Europe</h1>
      </body>
    </html>
    """
    root_html = """
    <html>
      <body>
        <a href="/contact-us">Contact us</a>
      </body>
    </html>
    """
    contact_html = """
    <html>
      <body>
        <p>Neem contact op via events@events.sw.siemens.com</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://events.sw.siemens.com/en-US/realizelive/europe/":
            return microsite_html
        if url == "https://events.sw.siemens.com":
            return root_html
        if url == "https://events.sw.siemens.com/contact-us":
            return contact_html
        if url == "https://www.rai.nl/en/calendar/realize-live-2026":
            return microsite_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "events@events.sw.siemens.com"


def test_official_site_search_tries_multiple_query_variants(monkeypatch) -> None:
    """Als de eerste query niets geeft, moet de contactlaag doorzoeken met latere expliciete varianten."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Rewire 2026",
        event_type="festival",
        organization_name="Rewire",
        city="Den Haag",
        source_url="https://festivalinfo.nl/festival/1234/Rewire-2026/",
    )

    queries: list[str] = []

    class DummyResponse:
        def __init__(self, text: str):
            self.text = text

        def raise_for_status(self) -> None:
            return None

    def fake_get(url: str, params=None, timeout=0, headers=None):  # type: ignore[override]
        query = (params or {}).get("q", "")
        queries.append(query)
        if "officiële website" in query:
            return DummyResponse("<html><body>Geen resultaat</body></html>")
        if "organisatie" in query:
            return DummyResponse(
                """
                <html>
                  <body>
                    <a href="https://rewirefestival.nl/organisatie">Organisatie</a>
                  </body>
                </html>
                """
            )
        return DummyResponse("<html><body></body></html>")

    monkeypatch.setattr("app.services.contacts.service.requests.get", fake_get)

    website = service._search_official_website_for_lead(lead)

    assert website == "https://rewirefestival.nl/organisatie"
    assert any("officiële website" in query for query in queries)
    assert any("organisatie" in query for query in queries)


def test_team_page_name_and_role_can_become_linkedin_fallback_contact(monkeypatch) -> None:
    """Een teampagina met naam + functie moet een bruikbaar named contact opleveren, ook zonder e-mail."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Grey Space Session",
        event_type="business event",
        organization_name="The Grey Space in the Middle",
        organization_website="https://thegreyspace.net",
        source_url="https://thegreyspace.net/program/grey-space-session",
    )

    root_html = """
    <html>
      <body>
        <a href="/about">About</a>
      </body>
    </html>
    """
    about_html = """
    <html>
      <body>
        <h1>Meet the people who work at The Grey Space</h1>
        <p>Marijke Cobbenhagen</p>
        <p>Director</p>
        <p>Epifania Queta</p>
        <p>Marketing & Communicatie Specialist</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://thegreyspace.net":
            return root_html
        if url == "https://thegreyspace.net/about":
            return about_html
        if url == "https://thegreyspace.net/program/grey-space-session":
            return root_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.full_name == "Epifania Queta"
    assert enriched.primary_contact.linkedin_url is not None
    assert "linkedin.com/search/results/people/" in enriched.primary_contact.linkedin_url


def test_search_fallback_kan_officiele_site_vinden_vanaf_aggregator(monkeypatch) -> None:
    """Als alleen een aggregator-event bekend is, moet de contactlaag zelf de officiële site kunnen vinden."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Lowlands",
        event_type="festival",
        organization_name="Lowlands",
        source_url="https://evenementen.nl/events/lowlands-999",
        location="Biddinghuizen, Nederland",
    )

    homepage_html = """
    <html>
      <body>
        <a href="/team">Team</a>
      </body>
    </html>
    """
    team_html = """
    <html>
      <body>
        <p>Eva van der Meer</p>
        <p>Head of Marketing</p>
      </body>
    </html>
    """

    monkeypatch.setattr(service, "_search_official_website_for_lead", lambda _lead: "https://lowlands.nl")

    def fake_fetch(url: str):
        if url == "https://evenementen.nl/events/lowlands-999":
            return "<html><body><h1>Lowlands</h1></body></html>"
        if url == "https://lowlands.nl":
            return homepage_html
        if url == "https://lowlands.nl/team":
            return team_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.full_name == "Eva van der Meer"
    assert enriched.primary_contact.linkedin_url is not None


def test_search_fallback_kan_team_about_pagina_op_officieel_domein_vinden(monkeypatch) -> None:
    """Als de site zelf geen link toont, mag een expliciet zoekresultaat op hetzelfde domein alsnog de teampagina opleveren."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Grey Space Session",
        event_type="business event",
        organization_name="The Grey Space in the Middle",
        organization_website="https://thegreyspace.net",
        source_url="https://thegreyspace.net/program/grey-space-session",
    )

    homepage_html = """
    <html>
      <body>
        <h1>The Grey Space</h1>
      </body>
    </html>
    """
    team_html = """
    <html>
      <body>
        <p>Epifania Queta</p>
        <p>Marketing & Communicatie Specialist</p>
      </body>
    </html>
    """
    search_html = """
    <html>
      <body>
        <a href="https://thegreyspace.net/about">About</a>
      </body>
    </html>
    """

    class FakeResponse:
        def __init__(self, text: str) -> None:
            self.text = text

        def raise_for_status(self) -> None:
            return None

    def fake_requests_get(*_args, **_kwargs):
        return FakeResponse(search_html)

    def fake_fetch(url: str):
        if url == "https://thegreyspace.net":
            return homepage_html
        if url == "https://thegreyspace.net/about":
            return team_html
        if url == "https://thegreyspace.net/program/grey-space-session":
            return homepage_html
        return None

    monkeypatch.setattr("app.services.contacts.service.requests.get", fake_requests_get)
    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.full_name == "Epifania Queta"
    assert enriched.primary_contact.linkedin_url is not None


def test_team_page_met_management_en_communicatie_rol_wordt_goed_herkend(monkeypatch) -> None:
    """Management- en communicatierollen op een team/about-pagina moeten named contacts opleveren."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Grey Space Session",
        event_type="business event",
        organization_name="The Grey Space in the Middle",
        organization_website="https://thegreyspace.net",
        source_url="https://thegreyspace.net/program/grey-space-session",
    )

    root_html = """
    <html>
      <body>
        <a href="/team">Team</a>
      </body>
    </html>
    """
    team_html = """
    <html>
      <body>
        <h1>Meet the people who work at The Grey Space</h1>
        <p>Daniëlle de Hoog</p>
        <p>Head of Operations</p>
        <p>Epifania Queta</p>
        <p>Marketing & Communicatie Specialist</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://thegreyspace.net":
            return root_html
        if url == "https://thegreyspace.net/team":
            return team_html
        if url == "https://thegreyspace.net/program/grey-space-session":
            return root_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert any(contact.full_name == "Epifania Queta" for contact in enriched.contacts)
    assert any(contact.full_name == "Daniëlle de Hoog" for contact in enriched.contacts)


def test_officiele_venue_domeinen_worden_niet_als_aggregator_behandeld(monkeypatch) -> None:
    """Venue-sites zoals Jaarbeurs moeten als officiële site worden gecrawld, niet als agenda-aggregator."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="De EmigratieBeurs 2026",
        event_type="business event",
        organization_name="Jaarbeurs",
        source_url="https://www.jaarbeurs.nl/agenda-item/emigratiebeurs/",
    )

    source_html = """
    <html>
      <body>
        <h1>De EmigratieBeurs 2026</h1>
      </body>
    </html>
    """
    root_html = """
    <html>
      <body>
        <a href="/contact">Contact</a>
      </body>
    </html>
    """
    contact_html = """
    <html>
      <body>
        <p>Marketing & events: elsje.van.vuuren@jaarbeurs.nl</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://www.jaarbeurs.nl/agenda-item/emigratiebeurs/":
            return source_html
        if url == "https://www.jaarbeurs.nl":
            return root_html
        if url == "https://www.jaarbeurs.nl/contact":
            return contact_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "elsje.van.vuuren@jaarbeurs.nl"


def test_linkedin_contact_with_confirmations_reaches_medium_confidence(monkeypatch) -> None:
    """A confirmed LinkedIn company page should not remain stuck below medium confidence."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Nationaal Congres Citymarketing",
        event_type="business event",
        organization_name="High Profile Events",
        source_url="https://www.events.nl/evenementenkalender/nationaal-congres-citymarketing",
    )

    platform_html = """
    <html>
      <body>
        <a href="https://www.linkedin.com/company/high-profile-events-bv/">LinkedIn bedrijf</a>
        <a href="https://www.linkedin.com/in/nina-bakker/">Marketing lead</a>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://www.events.nl/evenementenkalender/nationaal-congres-citymarketing":
            return platform_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)
    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.linkedin_url is not None
    assert enriched.primary_contact.confidence_score >= 0.6


def test_linkedin_employee_profile_derives_name_from_url(monkeypatch) -> None:
    """Een LinkedIn employee-profiel moet waar mogelijk een naam uit de URL afleiden."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Digital Growth Forum",
        event_type="business event",
        organization_name="Growth House",
        source_url="https://growthhouse.example/events/digital-growth-forum",
    )

    profile_html = """
    <html>
      <body>
        <a href="https://www.linkedin.com/in/sanne-bakker/">Sanne op LinkedIn</a>
      </body>
    </html>
    """

    monkeypatch.setattr(service, "_fetch_live_page", lambda _url: profile_html)
    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.full_name == "Sanne Bakker"
    assert enriched.primary_contact.linkedin_url == "https://www.linkedin.com/in/sanne-bakker/"


def test_named_contact_can_gain_verified_email_from_search_results(monkeypatch) -> None:
    """Een echte naam van een teampagina mag worden verrijkt met een publiek gevonden persoonsmail."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Grey Space Session",
        event_type="business event",
        organization_name="The Grey Space in the Middle",
        organization_website="https://thegreyspace.net",
        source_url="https://thegreyspace.net/program/grey-space-session",
    )

    root_html = """
    <html>
      <body>
        <a href="/about">About</a>
      </body>
    </html>
    """
    about_html = """
    <html>
      <body>
        <h1>Meet the people who work at The Grey Space</h1>
        <p>Epifania Queta</p>
        <p>Marketing & Communicatie Specialist</p>
      </body>
    </html>
    """
    search_html = """
    <html>
      <body>
        <div>Epifania Queta - epifania.queta@thegreyspace.net</div>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://thegreyspace.net":
            return root_html
        if url == "https://thegreyspace.net/about":
            return about_html
        if url == "https://thegreyspace.net/program/grey-space-session":
            return root_html
        return None

    class FakeResponse:
        def __init__(self, text: str) -> None:
            self.text = text

        def raise_for_status(self) -> None:
            return None

    def fake_requests_get(*_args, **_kwargs):
        return FakeResponse(search_html)

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)
    monkeypatch.setattr("app.services.contacts.service.requests.get", fake_requests_get)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.full_name == "Epifania Queta"
    assert enriched.primary_contact.email == "epifania.queta@thegreyspace.net"


def test_founder_email_beats_generic_sales_inbox(monkeypatch) -> None:
    """Een naamgebonden founder-contact moet boven een generieke sales inbox komen."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="City Launch Night",
        event_type="product launch",
        organization_name="Launch Collective",
        organization_website="https://launchcollective.example",
        source_url="https://launchcollective.example/events/city-launch-night",
    )

    homepage_html = """
    <html>
      <body>
        <a href="/contact">Contact</a>
      </body>
    </html>
    """
    contact_html = """
    <html>
      <body>
        <p>Reach us via sales@launchcollective.example</p>
        <p>Direct: emma.jansen@launchcollective.example</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://launchcollective.example":
            return homepage_html
        if url == "https://launchcollective.example/contact":
            return contact_html
        if url == "https://launchcollective.example/events/city-launch-night":
            return homepage_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)
    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "emma.jansen@launchcollective.example"
    assert enriched.fallback_contact is not None
    assert enriched.fallback_contact.email == "sales@launchcollective.example"


def test_schema_contact_wordt_meegenomen_als_bruikbaar_named_contact(monkeypatch) -> None:
    """JSON-LD person/contactPoint data moet bruikbare outreachcontacten opleveren."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Retail Experience Day",
        event_type="business event",
        organization_name="Retail Experience House",
        organization_website="https://retailexperience.example",
        source_url="https://retail.example/events/retail-experience-day",
    )

    homepage_html = """
    <html>
      <head>
        <script type="application/ld+json">
        {
          "@context": "https://schema.org",
          "@graph": [
            {
              "@type": "Person",
              "name": "Sanne de Vries",
              "jobTitle": "Marketing Manager",
              "email": "sanne@retailexperience.example",
              "sameAs": ["https://www.linkedin.com/in/sanne-devries/"]
            },
            {
              "@type": "Organization",
              "name": "Retail Experience House",
              "contactPoint": {
                "@type": "ContactPoint",
                "contactType": "press",
                "email": "press@retailexperience.example"
              }
            }
          ]
        }
        </script>
      </head>
      <body></body>
    </html>
    """

    monkeypatch.setattr(service, "_fetch_live_page", lambda _url: homepage_html)
    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "sanne@retailexperience.example"
    assert enriched.primary_contact.full_name == "Sanne de Vries"
    assert enriched.primary_contact.linkedin_url == "https://www.linkedin.com/in/sanne-devries/"


def test_mailto_context_geeft_naam_en_rol_mee(monkeypatch) -> None:
    """Mailto-links met directe context moeten naam en rol beter afleiden."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Proef Utrecht",
        event_type="festival",
        organization_name="Proef Utrecht",
        organization_website="https://proefutrecht.example",
        source_url="https://proefutrecht.example",
    )

    html = """
    <html>
      <body>
        <p>Perscontact Nina Bakker - Communications Manager -
          <a href="mailto:nina.bakker@proefutrecht.example">Mail Nina</a>
        </p>
      </body>
    </html>
    """

    monkeypatch.setattr(service, "_fetch_live_page", lambda _url: html)
    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "nina.bakker@proefutrecht.example"
    assert enriched.primary_contact.full_name == "Nina Bakker"
    assert enriched.primary_contact.role == "Communications Manager"


def test_booking_inbox_is_treated_as_generic_fallback(monkeypatch) -> None:
    """Booking- en reserveringsmailboxen mogen niet boven een naamgebonden contact eindigen."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Venue Showcase",
        event_type="business event",
        organization_name="Venue Showcase",
        organization_website="https://venueshowcase.example",
        source_url="https://venueshowcase.example",
    )

    homepage_html = """
    <html>
      <body>
        <a href="/contact">Contact</a>
      </body>
    </html>
    """
    contact_html = """
    <html>
      <body>
        <p>boekingen via booking@venueshowcase.example</p>
        <p>Marketing: laura.jansen@venueshowcase.example</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://venueshowcase.example":
            return homepage_html
        if url == "https://venueshowcase.example/contact":
            return contact_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)
    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "laura.jansen@venueshowcase.example"
    assert enriched.fallback_contact is not None
    assert enriched.fallback_contact.email == "booking@venueshowcase.example"


def test_horeca_owner_beats_generic_marketing_guess(monkeypatch) -> None:
    """Bij horeca mag een naamgebonden owner/commercial contact praktisch hoger uitkomen."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Beach Club Seizoen 2026",
        event_type="horeca content opportunity",
        lead_type="business lead",
        niche="horeca & hospitality",
        organization_name="Beach Club Sol",
        organization_website="https://beachclubsol.example",
        source_url="https://beachclubsol.example",
    )

    html = """
    <html>
      <body>
        <p>Eigenaar Emma de Vries - <a href="mailto:emma@beachclubsol.example">emma@beachclubsol.example</a></p>
        <p>Marketing - <a href="mailto:info@beachclubsol.example">info@beachclubsol.example</a></p>
      </body>
    </html>
    """

    monkeypatch.setattr(service, "_fetch_live_page", lambda _url: html)
    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "emma@beachclubsol.example"


def test_partner_page_link_yields_partnerships_role(monkeypatch) -> None:
    """Partner- en sponsorpagina's moeten als partnerships-ingang worden behandeld."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Retail Experience Week",
        event_type="business event",
        organization_name="Retail Experience Week",
        organization_website="https://retailexperienceweek.example",
        source_url="https://retailexperienceweek.example",
    )

    homepage_html = """
    <html>
      <body>
        <a href="/partners">Partners</a>
      </body>
    </html>
    """
    partner_html = """
    <html>
      <body>
        <p>Partnering: partnerships@retailexperienceweek.example</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://retailexperienceweek.example":
            return homepage_html
        if url == "https://retailexperienceweek.example/partners":
            return partner_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)
    enriched = service.find_contacts(lead)

    assert any(contact.role == "Partnerships Manager" for contact in enriched.contacts)


def test_contact_research_follows_zakelijke_venue_paths_for_named_contacts(monkeypatch) -> None:
    """Venue-sites met een zakelijke ingang moeten named contacts daarachter kunnen opleveren."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Venue Business Day",
        event_type="business event",
        organization_name="Venue House",
        organization_website="https://venuehouse.example",
        source_url="https://venuehouse.example",
    )

    homepage_html = """
    <html>
      <body>
        <a href="/zakelijk">Zakelijk</a>
      </body>
    </html>
    """
    zakelijke_html = """
    <html>
      <body>
        <a href="/pers/contact">Pers & contact</a>
      </body>
    </html>
    """
    pers_html = """
    <html>
      <body>
        <p>Laura Jansen - Communications Manager - laura.jansen@venuehouse.example</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://venuehouse.example":
            return homepage_html
        if url == "https://venuehouse.example/zakelijk":
            return zakelijke_html
        if url == "https://venuehouse.example/pers/contact":
            return pers_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "laura.jansen@venuehouse.example"
    assert enriched.primary_contact.full_name == "Laura Jansen"


def test_contact_research_kiest_geen_gokpad_zonder_expliciete_link(monkeypatch) -> None:
    """Zonder expliciete contact- of teampagina mag de bot geen /contact-pad gokken."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Retail Night Live",
        event_type="business event",
        organization_name="Retail Night Live",
        organization_website="https://retailnightlive.example",
        source_url="https://retailnightlive.example",
    )

    homepage_html = """
    <html>
      <body>
        <h1>Retail Night Live</h1>
      </body>
    </html>
    """
    contact_html = """
    <html>
      <body>
        <p>Pers en marketing: lisa.dekker@retailnightlive.example</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://retailnightlive.example":
            return homepage_html
        if url == "https://retailnightlive.example/contact":
            return contact_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)
    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is None
    assert enriched.fallback_contact is None


def test_contact_research_derives_name_and_role_from_email_context(monkeypatch) -> None:
    """Naam en functie rond een e-mailadres moeten als contextsignaal worden gebruikt."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Amsterdam Launch Week",
        event_type="business event",
        organization_name="Launch Week Amsterdam",
        organization_website="https://launchweek.example",
        source_url="https://launchweek.example",
    )

    homepage_html = """
    <html>
      <body>
        <a href="/press">Pers</a>
      </body>
    </html>
    """
    press_html = """
    <html>
      <body>
        <p>Perscontact Nina Bakker - Communications Manager - nina.bakker@launchweek.example</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://launchweek.example":
            return homepage_html
        if url == "https://launchweek.example/press":
            return press_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)
    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.full_name == "Nina Bakker"
    assert enriched.primary_contact.role == "Communications Manager"
    assert enriched.primary_contact.email == "nina.bakker@launchweek.example"


def test_contact_research_guesses_geen_naam_uit_mailadres_alleen(monkeypatch) -> None:
    """Een persoonsmail zonder expliciete naam in de pagina mag niet als named contact worden gepresenteerd."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Launch Demo Day",
        event_type="business event",
        organization_name="Launch Demo",
        organization_website="https://launchdemo.example",
        source_url="https://launchdemo.example",
    )

    homepage_html = """
    <html>
      <body>
        <a href="/contact">Contact</a>
      </body>
    </html>
    """
    contact_html = """
    <html>
      <body>
        <p>Voor pers en events: nina.bakker@launchdemo.example</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://launchdemo.example":
            return homepage_html
        if url == "https://launchdemo.example/contact":
            return contact_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)
    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "nina.bakker@launchdemo.example"
    assert enriched.primary_contact.full_name is None


def test_live_page_research_can_discover_external_brand_domain_from_raw_html(monkeypatch) -> None:
    """Microsites should be allowed to jump to a branded external domain found in raw HTML."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="Realize LIVE",
        event_type="business event",
        organization_name="Siemens Digital Industries Software",
        organization_website="https://events.sw.siemens.com/en-US/realizelive/europe/",
        source_url="https://www.rai.nl/en/calendar/realize-live-2026",
    )

    microsite_html = """
    <html>
      <body>
        <script>
          const brandUrl = "https://www.siemens.com/en-us";
        </script>
      </body>
    </html>
    """
    siemens_html = """
    <html>
      <body>
        <a href="https://press.siemens.com/global/en/pressrelease/demo">Press</a>
      </body>
    </html>
    """
    press_html = """
    <html>
      <body>
        <p>Media contact: claire.jansen@siemens.com</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://events.sw.siemens.com/en-US/realizelive/europe/":
            return microsite_html
        if url == "https://www.siemens.com/en-us":
            return siemens_html
        if url == "https://press.siemens.com/global/en/pressrelease/demo":
            return press_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    assert enriched.primary_contact is not None
    assert enriched.primary_contact.email == "claire.jansen@siemens.com"


def test_programma_pagina_telt_niet_als_teamcontact(monkeypatch) -> None:
    """Programma- of sprekerspagina's mogen geen organisatieteam-contacten opleveren."""
    service = ContactIntelligenceService()
    lead = LeadCandidate(
        event_name="AI Marketing Event",
        event_type="business event",
        organization_name="AI Marketing Event",
        organization_website="https://events.frankwatching.com/aimarketingevent/",
        source_url="https://www.events.nl/evenementenkalender/ai-marketing-event",
    )

    homepage_html = """
    <html>
      <body>
        <a href="/programma">Programma</a>
      </body>
    </html>
    """
    programma_html = """
    <html>
      <body>
        <h2>Door AI verandert marketing razendsnel</h2>
        <p>Patrick Klerks</p>
        <p>Spreker</p>
      </body>
    </html>
    """

    def fake_fetch(url: str):
        if url == "https://events.frankwatching.com/aimarketingevent/":
            return homepage_html
        if url == "https://events.frankwatching.com/aimarketingevent/programma":
            return programma_html
        if url == "https://www.events.nl/evenementenkalender/ai-marketing-event":
            return homepage_html
        return None

    monkeypatch.setattr(service, "_fetch_live_page", fake_fetch)

    enriched = service.find_contacts(lead)

    names = {contact.full_name for contact in enriched.contacts if contact.full_name}
    assert "Patrick Klerks" not in names
    assert "Door AI" not in names
