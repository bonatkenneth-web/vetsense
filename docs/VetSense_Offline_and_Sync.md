# VetSense offline storage and synchronization

## Implemented prototype behavior

- The browser stores each case, its poultry type, observations, duration, and
  photo Blob in IndexedDB before sending a request to the local VetSense API.
- Each saved case receives a browser-generated UUID. The server stores that ID
  and a SHA-256 digest of the submitted case fields and image bytes.
- `POST /api/sync` acknowledges a new case. Repeating the same ID and payload
  returns the existing case without storing a second photo. Reusing an ID with
  changed content returns HTTP 409.
- Failed network and server errors remain in IndexedDB. Foreground retry uses
  exponential backoff with jitter, and retries resume when the app is opened
  again or connectivity returns. Browsers that support Background Sync may
  retry while the page is closed.
- The case list shows local, sending, waiting, acknowledged, failed, and
  conflict states. Deleting a browser copy does not delete a server copy.

## Current limits

- Background Sync support and scheduling vary by browser. If unavailable,
  retry requires the app to remain open or be opened again.
- The whole photo is uploaded again after a failed request. Chunked or resumable
  uploads are not implemented; the local Blob is retained for retries.
- A conflict is visible but has no resolution workflow yet.
- IndexedDB is not encrypted by this prototype and browser storage may be
  cleared or evicted. Use a device and browser profile the farmer controls.
- The local server has no accounts, access control, TLS, or remote deployment
  safeguards. Do not expose it to an untrusted network.
- Downloaded approved knowledge, veterinarian review records, and analysis
  results are not part of the browser's offline library yet.

## Database migration

`image_observations.client_case_id` stores the idempotency key and
`sync_payload_sha256` stores the request fingerprint. A partial unique index
allows existing records without client IDs while preventing duplicate IDs for
new synchronized cases. `python3 migrate.py` backs up the database before
adding these columns and the index.
