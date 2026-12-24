# CP003 Node verification

Node v22.16.0, isolated execution of the supplied Gemini candidate and reconstructed pinned acceptance test and bridge parser tests.

- Baseline SHA-256: `5463f9916620846065cd20fdcc3e601889643c6c88cdd652ad274ee10896f157` (matches pending task).
- Candidate SHA-256: `80fbea9268c7d1d8574af483cc26596e24c25aacb9e1f86aa5977ce940f43e81`.
- Baseline: 1 pass, 2 fail (missing platformFixtureContract).
- Candidate: 3 pass, 0 fail.
- CP003 parser regression: 4 pass, 0 fail.

The malformed-markers baseline test passes because missing function also raises TypeError. Browser lifecycle, actual scheduled capture, local arm state, API lane and delivery remain unverified. No main changes or paid API calls.
