# AGENTS.md — backend/tests/fixtures

Sample documents for parser and pipeline tests. This directory currently has no fixture files; tests build PDFs procedurally (`tests/conftest.py::make_lab_pdf`, `make_scan_lab_pdf`).

# Rules for adding fixtures

- Synthetic or irreversibly de-identified only. Replace name, ID number, phone, address, and any face or barcode.
- Keep each PDF ≤ 5MB and the directory total ≤ 30MB.
- Register every file in `README.md`: source (built/de-identified), page count, expected extracted lab rows, known difficulties.
- Prefer a procedural builder when the case is simple; add a binary file only when layout (merged cells, stamps, handwriting) cannot be reproduced in code.
- Every new fixture needs a golden structured-output test; a fixture without an assertion is dead weight.
- Do not put real hospital report numbers, QR codes, or doctor names in fixtures, even if the person is fictional.
