# Architectuur B&L Productions Platform

## Agent Architectuur

De applicatie gebruikt een gecontroleerde multi-agent architectuur met LangGraph.

### Agents

- `Supervisor Agent`
  Start de workflow, bewaakt de volgorde, registreert outputs, valideert resultaten en plant reruns wanneer een agent nog geen bruikbare output heeft opgeleverd.
- `Discovery Agent`
  Vindt events en andere leadkansen via demo-fixtures of live bronadapters en normaliseert de ruwe output.
- `Research Agent`
  Verrijkt leads met timingonderzoek, contentsignalen, visual quality inschatting en opportunity summaries.
- `Qualification Agent`
  Kent B2B/B2C-classificatie, budgetsignalen, service fit, prioriteit en een commerciële score toe.
- `Contact Intelligence Agent`
  Onderzoekt en rankt contactpersonen op relevantie, betrouwbaarheid en directheid.
- `Outreach Strategy Agent`
  Bepaalt outreach timing, lead temperature, service fit en aanbevolen strategie.
- `Outreach Copy Agent`
  Schrijft korte, professionele en gepersonaliseerde e-mail- en LinkedIn-drafts.
- `QA Agent`
  Controleert de lead op ontbrekende velden, slechte contactkeuze, generieke mailboxen, inconsistente reasoning en verkeerde prioriteit.
- `Sending Agent`
  Bepaalt per lead of outbound verantwoord `ready`, `review` of `blocked` is.
- `Reply Tracker Agent`
  Registreert monitoringstatus en voorbereidende tracking-events voor opvolging.
- `Learning Agent`
  Vat tracking-signalen per lead samen tot een concrete optimalisatierichting.

## Shared State

De workflow draait op één gedeelde state:

- [`app/schemas/pipeline_state.py`](/Users/floriswereldsma/B&L%20Productions/app/schemas/pipeline_state.py)

Belangrijke velden daarin:

- `company_context`
- `niche_context`
- `timing_strategy`
- `raw_leads`
- `raw_events`
- `discovered_entities`
- `normalized_events`
- `researched_entities`
- `qualified_events`
- `leads`
- `contact_candidates`
- `selected_contacts`
- `outreach_drafts`
- `validation_reports`
- `exports`
- `sending_logs`
- `reply_logs`
- `learning_signals`

De state bevat daarnaast workflowbesturing:

- `current_lead_index`
- `current_agent`
- `next_agent`
- `retry_counts`
- `workflow_status`

## Dataflow

De end-to-end flow is:

1. Discovery haalt events op uit bronadapters.
   In demo mode uit JSON/fixtures, in live mode uit publieke event listings en detailpagina's.
2. Normalizer maakt consistente event/lead-objecten.
3. Research verrijkt timing, niche, contentcontext en opportunity summaries.
4. Qualification/Scoring bepaalt commerciële waarde en service fit voor B&L Productions.
5. Contact Intelligence kiest primary, secondary en fallback contact.
6. Outreach Strategy bepaalt timing en invalshoek.
7. Outreach Copy genereert drafts.
8. QA valideert de lead en kan een rerun aanbevelen.
9. Sending markeert de lead als `ready`, `review` of `blocked`.
10. Reply tracking zet monitoring klaar voor opvolging.
11. Learning bouwt een eerste optimalisatiesamenvatting op.
12. Export schrijft CSV en JSON weg.
13. Persistence slaat events, leads, contact candidates en outreach drafts op in SQLite.

## Services

Businesslogica leeft in services:

- `app/services/discovery`
  Bronnen, normalisatie en deduplicatie
  Live bronnen omvatten Eventbrite, Meetup, Festivalinfo.nl, Events.nl, Jaarbeurs en RAI Amsterdam
- `app/services/research`
  Timingonderzoek, contentsignalen en opportunity summaries
- `app/services/scoring`
  Rule-based commerciële scoring en service fit
- `app/services/contacts`
  Multi-source contact research en ranking
- `app/services/outreach`
  Strategy en copy
- `app/services/exports`
  CSV- en JSON-export
- `app/services/sending`
  Verzending voorbereiden, dagcaps bewaken en leads via Gmail op ready/review/sent zetten
  Inclusief Gmail preflight voor config- en optionele SMTP/IMAP-validatie
- `app/services/tracking`
  Reply- en monitoringevents opbouwen, inclusief Gmail IMAP-checks voor replies
- `app/services/learning`
  Eenvoudige samenvatting van engagement- en reply-signalen
- `app/services/review`
  Persistente review-queue voor menselijke goedkeuring van live leads
- `app/services/operations`
  Compacte readiness-, queue- en operationele snapshots voor API, scripts en dashboard
- `app/services/persistence`
  Mapping naar database records
- `app/services/pipeline`
  End-to-end workflowstart en integratie
- `app/services/llm`
  Voorbereide live-mode interface die in demo-mode alleen deterministic fallback output gebruikt

## Validatie

Validatie gebeurt op twee niveaus:

### Supervisor-validatie

De Supervisor checkt na elke agent of de minimale output aanwezig is:

- research moet reasoning hebben
- qualification moet score en prioriteit hebben
- contact intelligence moet een primary contact opleveren
  of expliciet aangeven dat alleen fallbackcontacten beschikbaar zijn
- outreach strategy moet een recommended outreach date hebben
- outreach copy moet drafts opleveren

Als dat niet zo is, kan dezelfde agent opnieuw draaien.

### QA-validatie

De QA Agent controleert onder andere:

- ontbrekende eventvelden
- irrelevante events
- slechte of generieke contactkeuze
- inconsistente prioriteit of reasoning
- fallback mailbox zonder motivatie
- geen bruikbaar outreachkanaal

De QA-output bevat:

- `validation_status`
- `validation_warnings`
- `qa_summary`
- `retry_recommendation`

## Beperkingen van de MVP

- Live discovery is nog niet stabiel genoeg om al als volledig productierijpe sales-feed te gelden
- Contact intelligence gebruikt rule-based extractie, geen live browser- of API-enrichment op schaal
- Er is een sales-ready Streamlit dashboard, maar nog geen volledige menselijke review- of CRM-workflow
- Sending, tracking en learning draaien nu als operationele agentketen met Gmail-koppeling, maar nog zonder multi-provider support of click-tracking
- Er is nu een live readiness-laag voor queue en Gmail, maar de echte eindvalidatie blijft afhankelijk van jouw live Gmail-credentials en echte replies
- Voor Gmail is er nu wel een preflightlaag, maar echte productievalidatie met jouw live account en echte replies blijft nog nodig
- De review-queue is lokaal en single-user; er is nog geen centrale backend of CRM-synchronisatie voor teamgebruik
- Geen migratielaag zoals Alembic; schema wordt direct met SQLAlchemy aangemaakt
- Live LLM-mode is voorbereid maar nog niet aangesloten op een echte providerclient
- LangGraph en Pydantic geven in deze lokale omgeving nog deprecation warnings, maar blokkeren de workflow niet
