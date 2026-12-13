# 🇨🇦 Local Finance Canada / Québec — Lite (free Agent Skill)

**Let your AI agent understand your bank CSV — without ever pasting it.**
**Laissez votre agent IA comprendre votre CSV bancaire — sans jamais le coller.**

- 🔒 100% local · Python 3 standard library only · **zero network code** (verify: `grep -nEi "urllib|requests|socket|http" scripts/` → nothing)
- 🏦 Desjardins · RBC · TD · BMO · Scotiabank · CIBC · generic — FR/EN headers, `;`/`,`, UTF-8/Latin-1, decimal commas
- 📊 Monthly income / spending / net, savings rate, top categories — `--lang fr|en`
- 🧩 Agent Skills format: Cursor · Claude Code · Codex · Windsurf

```bash
python3 scripts/analyze_lite.py samples/exemple_desjardins_fictif.csv --lang en
```

Install: copy this folder to `.cursor/skills/local-finance-ca-lite/` or `.claude/skills/local-finance-ca-lite/` (or your Codex skills folder), then ask your agent to analyze your CSV with the skill.

**Need more?** **Pro** — multi-account folders (CSV + OFX + PDF), reconciled PDF statements, transfer matching, subscriptions & price-hike alerts, anonymized LLM-safe mode, offline HTML dashboard, CELI/REER bridge → **https://payhip.com/satsskillz**

MIT license · Not financial advice · Sample data is 100% fictional
