# Chatbot answer quality report

Run on 2026-11-30 02:15. Each bot got its own test questions: questions the documents answer (with the document and facts the answer must contain) and questions it must refuse or pass to a person.

| Bot | Mode | Right source | Facts found | Refused right | False "don't know" | Median time | Cost per question | Verdict |
|---|---|---|---|---|---|---|---|---|
| Store support bot | offline | 19/20 | 15/20 | 5/5 | 0 | 0 ms | $0.0000 | **needs work:** facts found 75% (target 80%) |
| Handbook assistant | offline | 20/20 | 19/20 | 5/5 | 0 | 0 ms | $0.0000 | **ready** |

Targets: right source 90%, facts found 80%, refusals 100%, median answer time under 4000 ms.

*Offline mode* means no API key was set: the bot quotes the two best matching sentences instead of writing an answer, so "facts found" is lower than with Claude. Source and refusal checks work the same way.

## Store support bot

Tested: this computer, 25 questions, 20 passed. Total cost $0.0000, 90% of answers within 0 ms.

| ID | Question | Status | What went wrong |
|---|---|---|---|
| Q01 | How long do I have to return an item? | answered | missing: 30 days |
| Q04 | When will I get my money back after sending something back? | answered | cited faq.html instead of returns_and_refunds.pdf |
| Q09 | My hedge trimmer stopped working. How do I make a warranty claim? | answered | missing: order number |
| Q15 | How should I store my mower battery over the winter? | answered | missing: 50% |
| Q20 | What does delivery of a garden shed cost? | answered | missing: 39 EUR |

What to do:

- Wrong document cited (Q04): the question uses other words than the document. Add the customer's wording to the document (an FAQ line is enough) or give the section a clearer heading.
- Right document, fact missing (Q01, Q09, Q15, Q20): offline mode only quotes two sentences. With Claude the answer is written from the 5 best passages.

## Handbook assistant

Tested: this computer, 25 questions, 24 passed. Total cost $0.0000, 90% of answers within 0 ms.

| ID | Question | Status | What went wrong |
|---|---|---|---|
| Q12 | What is the deadline for submitting expense claims? | answered | missing: 30 days |

What to do:

- Right document, fact missing (Q12): offline mode only quotes two sentences. With Claude the answer is written from the 5 best passages.

Full answers for every question are in `quality_report.xlsx`, sheet `Questions`.
