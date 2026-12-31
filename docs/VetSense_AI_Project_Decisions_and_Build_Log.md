VetSense AI

*Project Decisions, Risks **&** Build Log | Version 1.0*

# 1. Decisions confirmed so far

| **Area** | **Current direction** | **Status** |
| --- | --- | --- |
| Working name | VetSense AI | Provisional |
| Initial market | Nigeria | Agreed direction |
| First animal group | Poultry: broilers, layers, day-old chicks and local chickens | Agreed direction |
| Product approach | AI-assisted animal-health education and visual observation | Agreed direction |
| Visual workflow | User captures sample/image; system identifies visible features, compares against reviewed knowledge and explains possible concerns | Agreed direction |
| First platform | Android first; prototype on laptop | Agreed direction |
| Development budget | Free tools during early development | Agreed direction |
| Offline | Offline educational content first; online AI/image analysis may come later | Proposed staging |
| Clinical boundary | No confirmed diagnosis or treatment/prescription in MVP | Safety requirement |

# 2. Open decisions to resolve

- Choose who drafts the first content: founder-led, AI-assisted with founder verification, or a combination.

- Identify a registered veterinary reviewer and agree on review scope.

- Define the first supported image categories and capture instructions.

- Decide image retention defaults and consent wording.

- Check applicable Nigerian veterinary practice, animal-health, data-protection and consumer-facing software requirements before a public pilot.

- Confirm whether the project name is available for business registration, domain and app stores before branding investment.

# 3. Initial risks and responses

| **Risk** | **Response** |
| --- | --- |
| False reassurance or incorrect visual interpretation | Limit claims, abstain when uncertain, require veterinary review and evaluate against labelled images. |
| Poor photo quality | Capture guidance and quality checks; ask for retake rather than guessing. |
| Lookalike conditions | Explain that visible features can have multiple causes; direct users to veterinary assessment. |
| Unreviewed or outdated knowledge | Approval workflow, source tracking, review dates and withdrawal mechanism. |
| Privacy exposure from farm images | Consent, data minimisation, secure storage, deletion and restricted access. |
| Scope grows too quickly | Poultry-only MVP and phase gates. |

# 4. Build log

| **Date** | **Milestone** | **Notes / next action** |
| --- | --- | --- |
| 30 Dec 2026 | Product scope revised | Visual observation is a core feature; update architecture and database before coding. |
| Next | Laptop environment check | Run python3 --version, sqlite3 --version and pwd in Ubuntu WSL2. |
| Next | Database setup | Create schema, add source register and a few sample educational records. |

Keep this file updated after each important project decision. Do not treat an idea as implemented until it has been tested.
