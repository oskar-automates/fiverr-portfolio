# Change report

## Summary

| Step | Rows |
|---|---:|
| Rows read from `customers_shop.csv` | 300 |
| Rows read from `customers_newsletter.xlsx` | 200 |
| Empty rows removed | 10 |
| Duplicates removed | 72 |
| Rows sent to `needs_review` | 8 |
| **Clean rows written** | **410** |

## Values fixed

| Column | Values fixed |
|---|---:|
| Email | 219 |
| First name | 218 |
| Last name | 189 |
| Phone | 361 |
| Signup date | 315 |
| City | 177 |

Fixes include: extra spaces, letter case, phone numbers in one format (+1 / +44), dates in one format (YYYY-MM-DD).
Empty fields filled in from a duplicate row: 2.

## Needs review

- customers_shop.csv row 53: email not recognised: 'joshua.anderson at example.org'
- customers_shop.csv row 171: email not recognised: 'PAUL.MURPHY@'
- customers_shop.csv row 206: signup date not recognised: '13/45/2026'
- customers_shop.csv row 233: missing email
- customers_shop.csv row 241: phone not recognised: '555-12'
- customers_newsletter.xlsx row 92: phone not recognised: '12345'
- customers_newsletter.xlsx row 98: missing email
- customers_newsletter.xlsx row 167: email not recognised: 'oliver.hughes@example'

## Warnings

None.
