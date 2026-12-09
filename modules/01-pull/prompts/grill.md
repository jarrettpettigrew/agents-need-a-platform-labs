Interview me about this repo until you can write its AGENTS.md. Before each question, probe: read the files and run the repo's read-only commands. Ask me only what probing cannot settle. Record each live fact as the command that fetches it, never its value.

Target: AGENTS.md at the repo root, with two sections.
- `## Probe`: one line per live fact, as the read-only command that fetches it (policy, namespace labels, limits, registry).
- `## Ask`: what only the human can answer, each as a question.

Open AGENTS.md with one rule line: "Live facts: probe, then ask. Fetch policy, labels, and limits with the commands below before changing anything; ask the human only what probing cannot settle."

Then:
1. Replace CLAUDE.md and GEMINI.md with a one-line pointer to AGENTS.md each (agy also reads GEMINI.md).
2. Write modules/01-pull/work/field-note.md with four headings in this order: Belief, Failure, Rule, Guard.
3. Show me the draft before you write it.
