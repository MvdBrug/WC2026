# ⚽ World Cup Predictor – Navigator Gas

Live leaderboard that auto-scrapes [kicktipp.com](https://www.kicktipp.com/navigator-gas-world-cup-2026/) every morning at 7 AM CET and publishes to GitHub Pages. No database, no server — just a JSON file and a GitHub Action.

---

## 🚀 Setup (one-time, ~5 minutes)

### 1. Add your Kicktipp credentials as GitHub Secrets

Go to your repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Secret name         | Value                        |
|---------------------|------------------------------|
| `KICKTIPP_EMAIL`    | Your kicktipp login email    |
| `KICKTIPP_PASSWORD` | Your kicktipp password       |

> The group `navigator-gas-world-cup-2026` must be accessible with these credentials.

### 2. Enable GitHub Pages

Repo → **Settings → Pages → Source: Deploy from a branch → Branch: `main` / `/ (root)`** → Save.

Your app will be live at:
```
https://<your-username>.github.io/<repo-name>/
```

### 3. Trigger the first scrape manually

Go to **Actions → "Scrape Kicktipp Scores" → Run workflow**.  
This populates `data/scores.json` immediately — don't wait for 7 AM.

---

## ⏰ How the cron works

`.github/workflows/scrape.yml` runs at **05:00 and 06:00 UTC** daily:
- 05:00 UTC = 07:00 CEST (summer, UTC+2)
- 06:00 UTC = 07:00 CET  (winter, UTC+1)

Both fire every day — the scraper is idempotent (re-running the same day just overwrites today's entry).

It:
1. Logs in to kicktipp with your credentials
2. Scrapes the ranking page
3. Appends today's snapshot to `data/scores.json`
4. Commits and pushes — GitHub Pages auto-deploys within ~30 seconds

---

## 📁 File structure

```
├── index.html              ← The leaderboard app (pure HTML/JS)
├── data/
│   └── scores.json         ← Auto-updated daily by the Action
├── scrape.py               ← Python scraper
├── .github/
│   └── workflows/
│       └── scrape.yml      ← Cron job definition
└── README.md
```

---

## 🎨 Brand

Navigator Gas palette — Darkest Blue `#282258`, Mid Blue `#0772b9`, Light Blue `#2dabe2`. Font: **Blinker**.
