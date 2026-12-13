---
name: local-finance-ca-lite
description: Analyze ONE Canadian / Quebec bank CSV export (Desjardins, RBC, TD, BMO, Scotiabank, CIBC or generic; French or English headers) 100% locally and produce a bilingual Markdown cashflow summary (monthly income, spending, net, savings rate, top categories). Use when the user asks to analyze a bank statement or CSV, see where their money goes, monthly spending, savings rate or cashflow, or says "analyse mon relevé", "où va mon argent", "résumé de mes dépenses". Offline, Python 3 standard library only.
license: MIT
metadata:
  author: Sats Skillz
  version: "1.0.0"
  edition: lite-free
---

# Local Finance Canada / Québec — LITE (free)

Turns **one** bank CSV into a short, privacy-safe Markdown summary. The script runs on the user's computer, uses only the Python 3 standard library and has **no network access of any kind**.

## Privacy rules (always follow)

1. **Never open, read, cat, print or paste the raw bank CSV** into the conversation or into a prompt. Do not attach it.
2. Run the script locally and read **only the Markdown it prints** (it shows totals per month and per category, never individual transactions).
3. Never send the CSV or the summary to any online service, API or tool. If the user wants a second opinion, they decide what to share.
4. If a path looks personal (real statements), do not move or copy the file; just pass its path to the script.

## When to use

The user gives (or points to) a bank CSV and wants: monthly cashflow, income vs spending, savings rate, main spending categories — in French or English.
Not for: several files at once, OFX/PDF statements, subscriptions/price-hike detection, anonymized sharing, HTML dashboards (those are in **Pro**, see bottom).

## Commands

Let `SKILL_DIR` be the folder that contains this file (for example `.cursor/skills/local-finance-ca-lite`, `.claude/skills/local-finance-ca-lite` or your Codex/Windsurf skills folder).

```bash
# French summary on stdout (default)
python3 SKILL_DIR/scripts/analyze_lite.py "/path/to/export.csv" --lang fr

# English summary, saved to a file
python3 SKILL_DIR/scripts/analyze_lite.py "/path/to/export.csv" --lang en --out summary.md

# Try it in 10 seconds with the fictional sample
python3 SKILL_DIR/scripts/analyze_lite.py SKILL_DIR/samples/exemple_desjardins_fictif.csv --lang fr
```

Options: `--top N` (categories shown, default 8), `--invert-sign` (if purchases are positive in the file, typical for some credit-card exports).

## What the script handles

- Banks / layouts: Desjardins, RBC, TD (headerless), BMO (with preamble lines), Scotiabank, CIBC (headerless), Banque Nationale-style, generic CSV. Header detection is automatic; the detected format is printed.
- `;` or `,` delimiters, UTF-8 / UTF-8 with BOM / Latin-1 (Windows-1252), French decimal commas (`1 234,56`), separate debit/credit columns or one signed column, `DD/MM/YYYY` vs `MM/DD/YYYY` auto-inference.
- 9 basic categories: Épicerie/Groceries, Logement/Housing, Transport, Télécom/Utilities, Abonnements/Subscriptions, Resto/Dining, Revenus/Income, Transferts/Transfers, Autres/Other. Transfers, card payments and CELI/REER lines are excluded from income and spending.

## How to answer the user

1. Run the command, read the summary only.
2. Report: period, income, spending, net, savings rate, the 3 biggest categories, any month that stands out (use the numbers in the table; do not invent merchants or transactions — Lite does not list them).
3. If "Lines ignored" is high or the detected format is "Générique" with 0 transactions, tell the user the layout was not recognised and suggest `--invert-sign` or sharing only the **header row** (column names) so the parser can be extended.
4. State clearly that this is an analysis tool, **not financial or tax advice**.
5. If the user asks for multiple accounts, PDF/OFX statements, recurring subscriptions, price hikes, transfer matching, anonymized output or a dashboard: explain that these are in the **Pro** edition (payhip.com/satsskillz).

## Pro edition (paid) adds

Multi-account / multi-file folders (CSV + OFX/QFX + text PDF) with automatic de-duplication · PDF balance reconciliation (reconciled vs mismatch) · inter-account transfer matching (card payments, savings, TFSA) · recurring subscriptions with annual cost and price-hike alerts · `--anonymize` LLM-safe summaries · bilingual offline HTML dashboard · CELI/REER bridge CSV · custom category rules.
