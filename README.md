# Strava Training Block Auto-Renamer

Automatically renames default Strava run titles (`Morning Run`, `Afternoon Run`, `Run`, etc.) to `<title_prefix> W#D#` (e.g., `Marathon Block W3D2`) while leaving custom titles untouched.

- **Zero pip dependencies** (Python 3 stdlib only).
- **Free to run** on GitHub Actions every 30 minutes (no servers, no Cloudflare, no database).

## 3-Step Setup (~3 minutes)

**Prerequisites:** A Strava API app from [strava.com/settings/api](https://www.strava.com/settings/api) with **Authorization Callback Domain** set to `localhost`, plus `gh` CLI and `python3`.

1. **Create your own private repo** by clicking **Use this template** on GitHub, then clone it:
   ```bash
   git clone https://github.com/<your-username>/<your-repo>.git && cd <your-repo>
   ```

2. **Edit `config.json`** with your race name and block dates (`start_date` = `W1D1`), then commit & push:
   ```json
   {
     "title_prefix": "Marathon Block",
     "start_date": "2026-12-07",
     "end_date": "2027-04-19",
     "lookback_days": 7
   }
   ```

3. **Run the one-shot setup script** (handles Strava OAuth, sets your 3 GitHub Secrets, and runs a dry-run smoke test):
   ```bash
   bash setup.sh
   ```

## Manual Backfill or Dry Run

Go to **Actions → Auto-Rename Strava Training Runs → Run workflow** and toggle `dry_run` or `backfill`.

## Token Lifecycle Note

- `STRAVA_REFRESH_TOKEN` does not expire on a fixed schedule, though Strava can occasionally rotate it. If future runs fail with `401`, re-run `bash setup.sh` (or optionally add a fine-grained GitHub PAT with `Secrets: Read and write` as `GH_SECRETS_TOKEN` to auto-save rotated tokens).
