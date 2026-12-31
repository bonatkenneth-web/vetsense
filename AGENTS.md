# VetSense AI

Poultry health education and visual-observation MVP for Nigeria. Read `docs/` before planning.
`docs/VetSense_AI_Project_Blueprint_v2.md` is the main scope document.

## Safety rules (never break these)
- Never claim a confirmed diagnosis or give a disease probability score.
- Never give medicines, doses, treatments or vaccination schedules.
- Never claim an ordinary photo shows microscopic or invisible disease.
- Only approved or published content may be retrieved. Never mark content approved yourself.
- Never invent sources, reviewers or veterinary facts. Label sample data PLACEHOLDER.
- Say clearly when the information is not enough, and point to a registered veterinarian.

## Environment
- Ubuntu on WSL2, laptop with 4 GB RAM.
- Python 3 standard library and SQLite. No large local AI models.
- Ask before installing anything.

## How to work
- One small step at a time. Show the plan before changing files.
- Explain in plain language for a beginner.
- Never edit `db/vetsense_starter.db`; work on a copy in `data/`.
- Test each step and report what was and was not tested.
