# B&L Productions Lead Intelligence Platform

Een lokaal draaibare sales- en lead intelligence applicatie voor B&L Productions. Het platform helpt om relevante events en contentgedreven bedrijven te vinden, commerciële kansen te beoordelen, contactpersonen te onderzoeken en gepersonaliseerde outreach voor te bereiden.

Het systeem redeneert steeds vanuit dezelfde businessvraag:

> Is dit een lead waarvoor B&L Productions met video, eventcontent of fotografie duidelijke commerciële waarde kan leveren?

## Project Uitleg

B&L Productions wil sneller commerciële kansen herkennen in events, merkactivaties en bedrijven met contentbehoefte. Dit platform brengt discovery, research, scoring, contact intelligence, outreach en QA samen in één gecontroleerde multi-agent workflow.

De MVP draait volledig lokaal met Python, FastAPI, SQLite, pandas, BeautifulSoup, Playwright en LangGraph.

## Features

- Lead discovery met meerdere bronadapters voor event listings en publieke sources
- Live discovery-adapters voor Eventbrite, Meetup, Festivalinfo.nl, Events.nl, Jaarbeurs en RAI Amsterdam
- Rule-based research timing, contentsignalen en opportunity summaries
- Qualification en scoring op commerciële relevantie voor B&L Productions
- Contact intelligence met multi-source research, ranking en primary/secondary/fallback contactselectie
- Outreach strategy en outreach copy in het Nederlands voor e-mail en LinkedIn
- QA Agent die leadkwaliteit controleert en retry-aanbevelingen geeft
- LangGraph-gebaseerde multi-agent orchestratie met gedeelde state
- SQLite persistence voor events, leads, contact candidates en outreach drafts
- CSV- en JSON-export voor wekelijkse leadlijsten
- extra sales-opvolgexports voor review, verzendqueue en dagelijkse opvolging
- FastAPI API voor health, research en pipeline-executie
- Streamlit demo-dashboard voor de nieuwste lead export
- Salesfilters op prioriteit, leadtype, niche, service fit en validatiestatus
- Operationele sending-, tracking- en learning-services voor de volgende outboundfase

## Architectuur

De applicatie is opgebouwd uit:

- `Supervisor Agent`: start de workflow, bewaakt de volgorde, controleert output en triggert reruns wanneer QA of validatie daar om vraagt
- `Discovery Agent`: ontdekt en normaliseert events en andere leadkansen
- `Research Agent`: verrijkt leads met timing-, content- en contextonderzoek
- `Qualification Agent`: bepaalt commerciële relevantie en score
- `Contact Intelligence Agent`: zoekt en rankt contactpersonen
- `Outreach Strategy Agent`: bepaalt outreach timing en invalshoek
- `Outreach Copy Agent`: genereert compacte outreach drafts
- `QA Agent`: valideert kwaliteit, consistentie en contactkeuze
- `Sending Agent`: bepaalt of een lead verzendklaar, review of geblokkeerd is
- `Reply Tracker Agent`: zet monitoring klaar voor opvolging en reply-analyse
- `Learning Agent`: vat tracking-signalen samen tot optimalisatie-aanwijzingen

Businesslogica leeft in services onder [`app/services`](/Users/floriswereldsma/B&L%20Productions/app/services), terwijl de agents vooral state-overgangen, logging en workflowcoördinatie doen.

De codebase bevat daarnaast een operationele voorbereidende laag voor outbound opvolging:

- [`app/services/sending`](/Users/floriswereldsma/B&L%20Productions/app/services/sending) voor veilige verzendvoorbereiding
- [`app/services/tracking`](/Users/floriswereldsma/B&L%20Productions/app/services/tracking) voor reply- en engagementevents
- [`app/services/learning`](/Users/floriswereldsma/B&L%20Productions/app/services/learning) voor eenvoudige feedbacksignalen en optimalisatiesamenvatting

## Installatie

1. Maak een virtuele omgeving aan:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

2. Installeer dependencies:

```bash
pip install -r requirements.txt
```

3. Kopieer environment variabelen:

```bash
cp .env.example .env
```

Belangrijkste variabelen:

- `APP_MODE=demo` voor fixture-first en geen live AI-calls
- `APP_MODE=live` voor echte discovery-bronnen
- `OUTREACH_LEAD_WEEKS`
- `OUTREACH_WINDOW_MIN_WEEKS`
- `OUTREACH_WINDOW_MAX_WEEKS`
- `EVENT_REFRESH_DAYS`
- `CONTACT_REFRESH_DAYS`
- `EXPORT_INTERVAL_DAYS`
- `GMAIL_ENABLED`
- `GMAIL_AUTO_SEND`
- `GMAIL_TRACK_REPLIES`
- `GMAIL_ADDRESS`
- `GMAIL_APP_PASSWORD`
- `GMAIL_FROM_NAME`

4. Installeer Playwright browser binaries:

```bash
playwright install
```

5. Initialiseer de database:

```bash
PYTHONPATH=. .venv/bin/python scripts/init_db.py
```

## Lokaal Draaien

Start de API:

```bash
PYTHONPATH=. .venv/bin/uvicorn app.main:app --reload
```

Controleer health:

- `GET http://localhost:8000/health`

Run discovery los:

```bash
PYTHONPATH=. .venv/bin/python scripts/run_discovery.py
```

Run de volledige pipeline:

```bash
PYTHONPATH=. .venv/bin/python -m scripts.run_sample_pipeline
```

Run de demo-mode pipeline:

```bash
APP_MODE=demo PYTHONPATH=. .venv/bin/python scripts/run_pipeline.py
```

Run discovery in live mode:

```bash
APP_MODE=live PYTHONPATH=. .venv/bin/python scripts/run_discovery.py
```

Bekijk welke discovery-bronnen nu sterk of zwak presteren:

```bash
APP_MODE=live PYTHONPATH=. .venv/bin/python scripts/discovery_source_report.py
```

Start de Streamlit demo:

```bash
APP_MODE=demo PYTHONPATH=. .venv/bin/streamlit run app/demo_dashboard.py
```

Start het dashboard op live exports:

```bash
APP_MODE=live PYTHONPATH=. .venv/bin/streamlit run app/demo_dashboard.py
```

## Dashboard Publiceren

Voor publicatie van alleen het dashboard is de snelste en netste route nu een Docker- of Procfile-platform zoals Render of Railway.

De benodigde bestanden staan klaar:

- [`/Users/floriswereldsma/B&L Productions/Dockerfile`](/Users/floriswereldsma/B&L%20Productions/Dockerfile)
- [`/Users/floriswereldsma/B&L Productions/Procfile`](/Users/floriswereldsma/B&L%20Productions/Procfile)
- [`/Users/floriswereldsma/B&L Productions/scripts/start_dashboard.sh`](/Users/floriswereldsma/B&L%20Productions/scripts/start_dashboard.sh)

### Aanbevolen productie-instellingen

Zet minimaal deze environment variables op je hostingplatform:

```bash
APP_MODE=live
APP_ENV=production
APP_DEBUG=false
ENABLE_LIVE_LLM=true
OPENAI_API_KEY=...
OPENAI_MODEL=gpt-5-mini
DATABASE_URL=sqlite:////var/data/event_outreach.db
EXPORT_DIR=/var/data/exports
```

Optioneel voor Gmail:

```bash
GMAIL_ENABLED=true
GMAIL_AUTO_SEND=false
GMAIL_TRACK_REPLIES=true
GMAIL_ADDRESS=...
GMAIL_APP_PASSWORD=...
GMAIL_FROM_NAME=B&L Productions
```

### Let op bij productie

- Gebruik bij voorkeur een platform met een **persistent disk**, omdat SQLite en exports anders verloren gaan bij een herstart.
- Zonder persistent disk blijft het dashboard wel opstarten, maar verlies je opgeslagen events, contacten en drafts.
- De app luistert in productie automatisch op de `PORT` die het platform meegeeft.

### Render / Railway

Gebruik als startcommando:

```bash
./scripts/start_dashboard.sh
```

Of laat het platform de `Dockerfile` direct bouwen.

### Lokaal testen zoals productie

```bash
PORT=8501 APP_MODE=live PYTHONPATH=. ./scripts/start_dashboard.sh
```

Verzend live leads via Gmail:

```bash
APP_MODE=live GMAIL_ENABLED=true GMAIL_AUTO_SEND=true GMAIL_TRACK_REPLIES=true PYTHONPATH=. .venv/bin/python scripts/run_pipeline.py
```

Controleer eerst of Gmail goed staat ingesteld:

```bash
APP_MODE=live GMAIL_ENABLED=true GMAIL_AUTO_SEND=true GMAIL_TRACK_REPLIES=true PYTHONPATH=. .venv/bin/python scripts/check_gmail_setup.py
```

Controleer daarna of live operations als geheel klaarstaan:

```bash
APP_MODE=live PYTHONPATH=. .venv/bin/python scripts/live_readiness_report.py
```

Bekijk daarna welke live setup-stappen nog openstaan:

```bash
APP_MODE=live PYTHONPATH=. .venv/bin/python scripts/live_setup_checklist.py
```

Vraag daarna één gecombineerd operations-overzicht op:

```bash
APP_MODE=live PYTHONPATH=. .venv/bin/python scripts/operations_report.py
```

Verwerk daarna alleen goedgekeurde leads uit de review-queue:

```bash
APP_MODE=live GMAIL_ENABLED=true GMAIL_AUTO_SEND=true GMAIL_TRACK_REPLIES=true PYTHONPATH=. .venv/bin/python scripts/process_send_queue.py
```

Synchroniseer daarna replies terug uit Gmail:

```bash
APP_MODE=live GMAIL_ENABLED=true GMAIL_TRACK_REPLIES=true PYTHONPATH=. .venv/bin/python scripts/sync_replies.py
```

Of via de API:

```bash
curl -X POST http://localhost:8000/pipeline/run \
  -H "Content-Type: application/json" \
  -d '{"batch_name":"weekly-event-outreach","max_leads":2,"use_demo_source":true,"include_benelux":true}'
```

## Pipeline Uitleg

De volledige lokale pipeline doet achter elkaar:

1. Leads vinden uit demo- en scrape-adapters
2. Leads normaliseren en dedupliceren
3. Leads verrijken met research timing
4. Leads scoren op commerciële relevantie voor B&L Productions
5. Contactpersonen vinden en ranken
6. Outreach strategy bepalen
7. Outreach drafts genereren
8. QA-validatie uitvoeren
9. Verzendstatus, trackingstatus en learning-signalen opbouwen
10. CSV- en JSON-export maken
11. Gestructureerde export voor review- en verzendqueue wegschrijven

De standaard workflow gebruikt de LangGraph multi-agent flow uit [`app/agents/workflow.py`](/Users/floriswereldsma/B&L%20Productions/app/agents/workflow.py).

Voor een snelle demo zonder verplichte externe AI-calls gebruikt [`scripts/run_pipeline.py`](/Users/floriswereldsma/B&L%20Productions/scripts/run_pipeline.py) lokale voorbeelddata uit [`data/demo_events.json`](/Users/floriswereldsma/B&L%20Productions/data/demo_events.json) en deterministische services. Die demo-run schrijft `weekly_leads.csv` en `weekly_leads.json` naar [`data/exports`](/Users/floriswereldsma/B&L%20Productions/data/exports).

In live mode gebruikt discovery openbare eventplatforms en venuekalenders als listing sources, met detail-extractie via `requests`/BeautifulSoup en Playwright waar nodig.

Naast de volledige export schrijft de app nu ook compacte sales-opvolgexports weg:

- `*_sales_followup.csv`
- `*_sales_followup.json`

Deze bevatten vooral de praktische opvolgvelden voor sales, zoals QA-status, reviewstatus, verzendklaar, volgende stap en opvolgdatum.

## Demo-Mode

- `APP_MODE=demo` is de veilige standaard
- er worden geen echte OpenAI-calls gedaan zolang `ENABLE_LIVE_LLM=false` staat
- alle output komt uit lokale voorbeelddata en rule-based services
- het dashboard leest direct de nieuwste export uit `data/exports`
- discovery blijft volledig bruikbaar met fixtures en lokale HTML-bronnen

## Live-Mode

- live-mode ondersteunt nu echte OpenAI-calls via `OPENAI_API_KEY`, `OPENAI_MODEL` en `ENABLE_LIVE_LLM`
- de centrale LLM-interface staat in [`app/services/llm/interface.py`](/Users/floriswereldsma/B&L%20Productions/app/services/llm/interface.py)
- demo-mode blijft volledig bruikbaar zonder key of live provider
- live LLM-calls zijn bewust guarded achter configuratie en vallen bij fouten automatisch terug op de bestaande deterministische teksten
- researchsamenvattingen, opportunity summaries en outreachteksten kunnen in live-mode nu echt met het gekozen OpenAI-model worden aangescherpt
- de discovery service gebruikt in live mode bronadapters voor Eventbrite, Meetup, Festivalinfo.nl, Events.nl, Jaarbeurs en RAI Amsterdam
- live contactresearch bezoekt in deze fase ook relevante publieke contact-, over-ons- en mediapagina's om bruikbare contactkanalen te vinden
- live contactresearch kan nu ook vanaf platform- of kalenderpagina's doorstappen naar een officiële organisatorsite als daar een duidelijke websiteverwijzing staat
- Gmail kan in live-mode outbound e-mails versturen via een app-wachtwoord en schrijft provider-, bericht- en trackingstatus terug in de leadexport
- reply monitoring gebruikt Gmail IMAP wanneer `GMAIL_TRACK_REPLIES=true` staat
- [`scripts/check_gmail_setup.py`](/Users/floriswereldsma/B&L%20Productions/scripts/check_gmail_setup.py) voert eerst een Gmail preflight uit voordat je echt gaat verzenden
- [`scripts/live_readiness_report.py`](/Users/floriswereldsma/B&L%20Productions/scripts/live_readiness_report.py) geeft in één overzicht terug of live export, queue en Gmail klaar zijn voor operations
- [`scripts/live_setup_checklist.py`](/Users/floriswereldsma/B&L%20Productions/scripts/live_setup_checklist.py) laat precies zien welke live setup-stappen nog openstaan voor B&L Productions
- [`scripts/operations_report.py`](/Users/floriswereldsma/B&L%20Productions/scripts/operations_report.py) combineert readiness, checklist en queue in één operationeel overzicht
- [`scripts/discovery_source_report.py`](/Users/floriswereldsma/B&L%20Productions/scripts/discovery_source_report.py) laat per live bron zien hoeveel ruwe en geldige discovery-resultaten er zijn
- het live bronrapport wordt nu ook gecachet in [`data/exports/discovery_source_report_live.json`](/Users/floriswereldsma/B&L%20Productions/data/exports/discovery_source_report_live.json), zodat dashboard en API niet van een verse fetch afhangen
- het dashboard heeft nu een persistente review-queue waarmee leads op `approved`, `blocked` of `pending` gezet kunnen worden
- [`scripts/process_send_queue.py`](/Users/floriswereldsma/B&L%20Productions/scripts/process_send_queue.py) verwerkt alleen goedgekeurde live leads
- [`scripts/sync_replies.py`](/Users/floriswereldsma/B&L%20Productions/scripts/sync_replies.py) werkt replystatussen terug in de live export

## Gmail Koppelen

1. Zet in je Google-account een app-wachtwoord aan voor Mail.
2. Vul in `.env` minimaal deze velden:

```env
GMAIL_ENABLED=true
GMAIL_AUTO_SEND=true
GMAIL_TRACK_REPLIES=true
GMAIL_ADDRESS=jouwadres@gmail.com
GMAIL_APP_PASSWORD=je-app-wachtwoord
GMAIL_FROM_NAME=B&L Productions
GMAIL_TEST_CONNECTIONS=false
```

3. Zet `GMAIL_TEST_CONNECTIONS=true` als je ook meteen SMTP/IMAP-login wilt laten controleren.
4. Draai eerst [`scripts/check_gmail_setup.py`](/Users/floriswereldsma/B&L%20Productions/scripts/check_gmail_setup.py).
5. Draai daarna [`scripts/live_readiness_report.py`](/Users/floriswereldsma/B&L%20Productions/scripts/live_readiness_report.py).
6. Draai daarna [`scripts/live_setup_checklist.py`](/Users/floriswereldsma/B&L%20Productions/scripts/live_setup_checklist.py).
7. Draai daarna de live pipeline opnieuw.
8. Keur leads goed in het dashboard.
9. Draai daarna pas de verzendqueue.
10. Draai reply-sync om reacties terug te schrijven naar dashboard en exports.

Belangrijk:

- zonder `GMAIL_AUTO_SEND=true` zet het systeem leads alleen op `ready`
- met `GMAIL_TRACK_REPLIES=true` controleert de reply tracker op reacties in Gmail
- met `GMAIL_TEST_CONNECTIONS=true` worden ook SMTP- en IMAP-logins vooraf getest
- zonder geldige Gmail-gegevens blijft de lead veilig op `review` staan
- zonder `approved` reviewstatus verwerkt de verzendqueue een lead niet
- als Gmail auto-send of reply-tracking aan staat en de preflight faalt, stopt de queue voortaan bewust vroeg
- de verzendqueue respecteert de dagelijkse Gmail-cap en slaat al verzonden leads over
- naast de hoofdexport maakt de app nu ook compacte sales-opvolgexports voor review en dagelijkse opvolging

## Voorbeeld Output

```json
{
  "batch_name": "weekly-event-outreach",
  "lead_count": 2,
  "persisted_events": 2,
  "persisted_contacts": 6,
  "persisted_outreach_drafts": 2,
  "payload": {
    "lead_batch_name": "weekly-event-outreach",
    "leads": [
      {
        "event_name": "Future of Retail Summit 2026",
        "lead_type": "event lead",
        "niche": "zakelijke events",
        "priority": "HIGH",
        "lead_temperature": "cold",
        "service_fit": "eventregistratie en recapvideo",
        "recommended_outreach_date": "2026-07-07",
        "draft_email_subject": "Video-idee voor Future of Retail Summit 2026 in Amsterdam"
      }
    ]
  }
}
```

## Teststatus

De codebase is lokaal gevalideerd met:

```bash
PYTHONPATH=. .venv/bin/python -m pytest tests
```

Huidige status:

- `56 passed`

## Beperkingen van de MVP

- Live discovery is nog niet betrouwbaar genoeg om als volledig productierijpe salesbron te gelden
- Geen externe LLMs of externe enrichment APIs in scraping of contactextractie
- Live LLM-providerintegratie is alleen voorbereid, nog niet operationeel aangesloten
- Dashboard is sales-ready voor review en live opvolging, maar nog geen volledige CRM-sync
- Gmail-verzending en basis reply-monitoring zijn gekoppeld, maar open/click tracking en multi-provider support ontbreken nog
- De review-queue wordt nu lokaal in JSON opgeslagen, niet in een centrale multi-user backend
- LangGraph geeft momenteel alleen niet-blokkerende deprecation warnings in deze omgeving
