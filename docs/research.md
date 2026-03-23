# Research Module

## Marketing Timing Onderzoek

Deze module redeneert vanuit een praktische marketingaanname voor videoproductie rond events:

- videoproductie wordt vaak geboekt tussen 2 en 6 weken voor een event
- bij grotere events of in drukke seizoenen schuift dat vaak op naar 4 tot 8 weken vooraf

De standaardconfiguratie in de app is daarom:

- `OUTREACH_LEAD_WEEKS = 6`
- `OUTREACH_WINDOW_MIN = 4`
- `OUTREACH_WINDOW_MAX = 8`

De Research Agent gebruikt deze waarden als basisvenster voor outreach, tenzij een specifiek videotype een langere voorbereiding vraagt.

## Aannames

- het systeem werkt vanuit het perspectief van een videoproductiebedrijf dat snelle, professionele event content levert
- niet elk event heeft dezelfde productietijd nodig, dus videotype beïnvloedt de aanbevolen outreachdatum
- een event dat binnen 4-8 weken plaatsvindt is het meest interessant voor directe commerciële opvolging
- events verder weg zijn nog bruikbaar, maar vooral voor nurturing en vroege relatieopbouw

## Videoproductie Planning

De module gebruikt deze richtlijnen per videotype:

- Social media video: 3-6 weken
- Event aftermovie: 2-6 weken
- Product launch video: 6-12 weken
- Brand film: 8-16 weken
- Testimonial: 4-8 weken
- Trainingsvideo: 4-8 weken
- Explainer animatie: 10-16 weken

Voor eventtypes zoals festivals, congressen en business events kiest de Research Agent een waarschijnlijk passend videotype en koppelt daar een outreachadvies aan.

## Outreach Strategie

De timinglogica levert vijf kernuitkomsten:

- `calculate_days_until_event`
- `calculate_weeks_until_event`
- `calculate_recommended_outreach_date`
- `is_in_outreach_window`
- `determine_lead_temperature`

Lead temperature wordt zo bepaald:

- `HOT`: event binnen 4-8 weken
- `WARM`: event binnen 8-12 weken
- `COLD`: verder dan 12 weken

Bij elke lead maakt de module ook een `reasoning_summary`. Die vat samen:

- hoeveel weken het event nog weg is
- welk videotype waarschijnlijk relevant is
- wat de aanbevolen outreachdatum is
- of outreach nu, vroeg of laat voelt

Zo kan de Research Agent niet alleen timings berekenen, maar ook uitleggen waarom outreach voor videoproductie op dat moment logisch is.

## Vertaling naar B&L Productions

Voor B&L Productions gebruikt de researchlaag deze timing niet alleen voor eventvideo, maar ook als basis voor:

- eventregistratie en recapvideo
- social content op locatie
- eventfotografie
- corporate event coverage

De researchlaag combineert timing daarom met een praktische service-fit inschatting. Zo ontstaat niet alleen een aanbevolen outreachmoment, maar ook een eerste hypothese over welke dienst van B&L Productions het best past bij de lead.
