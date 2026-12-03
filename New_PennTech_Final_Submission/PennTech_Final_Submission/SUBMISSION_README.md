# PennTech Finance: final submission (Canvas checklist)

| Required item | File or folder |
|---|---|
| Microsoft Word document (SLR, identity, org structure, prototypes, comparison, app, architecture, integration matrix, AI, Paradigm Audit Report) | `PennTech_Project_Report.docx` |
| Company Model Paper | `PennTech_Company_Model_Paper.docx` |
| PowerPoint presentation | `PennTech_Presentation.pptx` |
| Imperative / Object-Oriented / Functional / Declarative prototypes, source and evidence | `prototypes/` |
| Two Racket DSL files | `racket/DSL_1.rkt`, `racket/DSL_2.rkt` |
| Final web application and source code | `penntech_finance_app/` (run `python penntech_finance.py`) |
| Architecture diagram | `diagrams/architecture.png` |
| Organizational chart | `diagrams/org_chart.png` |
| Four-Paradigm Integration Matrix | Report, Section 9.2 |
| Paradigm Audit Report | Report, Section 12; originals in `penntech_finance_app/audit/original/` |
| Web application link or instructor-approved access | Not included: add a link if you deploy it (Dockerfile provided), or give the instructor the folder |

## Do these before you submit
1. Open `racket/DSL_1.rkt` and `racket/DSL_2.rkt` in DrRacket and press Run. Run `raco test racket/DSL_1.rkt racket/DSL_2.rkt`.
   These files could not be run where they were written (Racket was not installed). Paste a screenshot into Report Section 11.
2. Run the app on your computer (`pip install -r requirements.txt`, `python penntech_finance.py`) and replace the simulated-price
   screenshots (Report Section 8.5) with your own if you want live prices shown.
3. Practise the demonstration using Report Section 14 (record it if your instructor wants a video).
4. Check the Paradigm Audit section: the prompts quoted are your real requests. Add your own notes if you want.
5. Add your name, section and date on the title page if your instructor needs them.
