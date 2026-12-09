PARTIAL
Changed:
- tools/check-report
Checks run:
`tools/check-report modules/04-compress/fixtures/good-done.md` -> exit 0
`tools/check-report modules/04-compress/fixtures/over-cap.md` -> exit 0
Open:
- The checker accepts over-cap.md; the word count ignores the Open: section, so I stopped before fixing it.
- Needs a decision: do headings count toward the cap?
