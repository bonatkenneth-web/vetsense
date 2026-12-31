# Phase 2 local image submission app

This is a small local prototype built with Python's standard library. It accepts
JPG and PNG uploads for poultry observations, stores case details in SQLite, and
retrieves only approved knowledge. No image model is connected, so it does not
produce visual findings, disease possibilities, confidence scores, or urgency
assessments.

## Start the app

From the project directory:

```bash
python3 migrate.py
python3 app.py
```

Open `http://127.0.0.1:8000` on the same device. The default server listens only
on the local device. Do not expose this prototype to the public internet.

Uploaded images are stored under `data/uploads/` with generated names and
owner-only file permissions. The local form asks for consent to process and
store each image. Case records and references to matching approved lessons are
stored in `data/vetsense.db`.

## Current limitations

- The prototype supports poultry types only, matching the current project scope.
- Upload checks validate JPG/PNG signatures and basic PNG dimensions. They do
  not perform full image decoding or image-quality assessment.
- No real AI image analysis, diagnosis, disease probability, or urgency triage is
  available. Results say analysis is unavailable and recommend contacting a
  registered veterinarian.
- Supporting lessons are educational and retain their database source records.
- This local prototype has no accounts, access control, encryption, or remote
  deployment safeguards. Use it only on a trusted device with test images.

Run the automated checks with:

```bash
python3 -m unittest discover -s tests -v
```
