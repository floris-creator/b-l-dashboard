## Agent Workflow

De applicatie gebruikt een gecontroleerde pipeline met een supervisor en specialistische agents. De agents zijn backend-logica en geven hun resultaten door via `PipelineState`.

### Hoofdvolgorde

1. `event_discovery`
2. `research`
3. `event_qualification`
4. `contact_intelligence`
5. `outreach_strategy`
6. `outreach_copy`
7. `qa`
8. `sending`
9. `reply_tracker`
10. `learning`

### Hoe de samenwerking werkt

- `SupervisorAgent` initialiseert de state en bewaakt de volgorde.
- `LangGraph` voert steeds exact één agentstap uit.
- Na elke stap schrijft de supervisor een record weg in `validation_reports`.
- Daarna valideert de supervisor de output.
- Als een stap onvoldoende output heeft, wordt die agent opnieuw geprobeerd tot `max_retries`.
- Na `learning` gaat de workflow naar de volgende lead.
- Als alle leads zijn verwerkt, eindigt de workflow op `done`.

### Data-overdracht tussen agents

- `event_discovery` vult de eerste leads in `state.leads`
- `research` verrijkt elke lead met context, signalen en samenvattingen
- `event_qualification` zet score, prioriteit en timing
- `contact_intelligence` zoekt en selecteert contactpersonen
- `outreach_strategy` bepaalt timing en outreach-hoek
- `outreach_copy` genereert onderwerp, e-mail en LinkedIn-tekst
- `qa` controleert kwaliteit en stuurt zo nodig terug naar eerdere stappen
- `sending` bepaalt verzendstatus en kanaal
- `reply_tracker` verwerkt reply- of monitoringstatus
- `learning` zet vervolgsignalen en opvolglogica

### Mermaid-overzicht

```mermaid
flowchart TD
    A["Supervisor initialiseert PipelineState"] --> B["Event Discovery Agent"]
    B --> C["Supervisor valideert discovery-output"]
    C --> D["Research Agent"]
    D --> E["Supervisor valideert research-output"]
    E --> F["Qualification Agent"]
    F --> G["Supervisor valideert score en prioriteit"]
    G --> H["Contact Intelligence Agent"]
    H --> I["Supervisor valideert contactkwaliteit"]
    I --> J["Outreach Strategy Agent"]
    J --> K["Supervisor valideert timing en angle"]
    K --> L["Outreach Copy Agent"]
    L --> M["Supervisor valideert drafts"]
    M --> N["QA Agent"]
    N --> O{"QA goed genoeg?"}
    O -- "Nee" --> H
    O -- "Ja" --> P["Sending Agent"]
    P --> Q["Reply Tracker Agent"]
    Q --> R["Learning Agent"]
    R --> S{"Nog een lead over?"}
    S -- "Ja" --> D
    S -- "Nee" --> T["Workflow completed"]
```

### Belangrijkste codepaden

- Workflow-opbouw: `app/agents/workflow.py`
- Orchestratie en validatie: `app/agents/supervisor_agent.py`
- Gedeelde state: `app/schemas/pipeline_state.py`
- End-to-end run: `app/services/pipeline.py`
