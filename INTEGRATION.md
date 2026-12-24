# Drive / Apps Script integration boundary

Public CI runs only committed synthetic fixtures. Never send Drive document IDs, task text, private patches, credentials or private repository metadata to public CI. No public webhook, dispatch payload, or private checkout.

Private operator path: Apps Script reads authorized task documents and writes proposals to private Result Inbox. A trusted local operator exports an explicitly reviewed envelope to the local Python bridge, with a durable local SQLite ledger. The existing bridge accepts synthetic fixtures only; real private execution requires a separate private adapter and explicit approval. Do not relabel private data as synthetic.

First smoke test: manually run the Apps Script local-only fixture function in the private script project; verify exactly one result and audit entry, rerun and verify no duplicate. No UrlFetchApp, Gemini, GitHub dispatch or triggers. Keep IDs in Script Properties. Do not deploy a web app.

Certification: commit e075ce0, run 51403762725, 38 tests OK; commit 3c3243a, run 51403812222, 44 tests OK. These certify synthetic Python CI only, not live Apps Script integration.
