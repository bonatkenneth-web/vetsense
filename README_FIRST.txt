# VetSense AI Build Pack

This pack replaces the earlier broad starter outline with a visual-observation-first poultry MVP.

## Folder guide
- `01_Project_Documents/`: product blueprint and scope.
- `02_Database/`: SQLite schema starter.
- `03_Content_and_Review_Templates/`: reusable content and veterinary review template.
- `04_Technical_Design/`: architecture and camera requirements.
- `05_Project_Governance/`: decisions, risks and build log.

## Important safety boundary
The camera feature supports image capture, quality checks and descriptions of visible features. It must not claim that an ordinary photo reveals microscopic/invisible disease or confirms a diagnosis. The first release must not prescribe medicines, doses, treatments or personalised vaccination schedules. Clinical material and escalation wording require registered veterinary review and appropriate Nigerian regulatory/legal review before public release.

## First laptop step
Open Ubuntu (WSL2) and run:
```bash
python3 --version
sqlite3 --version
pwd
```
Send the output before installing anything. We will build one small step at a time, keeping the 4 GB RAM laptop in mind.

## Database note
`schema.sql` is a starter schema, not a finished production database. It stores image metadata and text observations, not image files themselves. Actual image storage needs a separate secure storage design before real user images are collected.
