# Four paradigm prototypes (PennTech Finance)

All four solve the same small problem: **analyze a portfolio** (value, cost, gain, losing positions) on the same data
(AAPL, MSFT, AMD, SOFI and $5,000 cash). Expected result everywhere: value 8,134.40, cost 7,000.00, gain 1,134.40,
net worth 13,134.40, losing position AMD.

| Prototype | Paradigm | Folder | Language | Tests |
|---|---|---|---|---|
| 1 | Imperative | `1_imperative/` | Python | 5 unit tests |
| 2 | Object-oriented | `2_object_oriented/` | Java | 7 checks |
| 3 | Functional | `3_functional/` | Python (see also `racket/DSL_1.rkt`, `DSL_2.rkt`) | 7 unit tests |
| 4 | Declarative | `4_declarative/` | SQL in SQLite | 7 unit tests |

Run everything: `./run_all_tests.sh` (needs Python 3 and a Java JDK). Saved outputs: `evidence/`.

Each file's header comment explains how its paradigm is represented. Advantages, limitations and the four-paradigm
comparison table are in the project report, Section 7.
