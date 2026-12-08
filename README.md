# Galmee football data (GitHub Action)

1. Upload everything in this zip to the root of your GitHub Pages repo (keep the `.github`, `scripts` and `data` folders).
2. Repo -> Settings -> Actions -> General -> Workflow permissions -> **Read and write permissions** -> Save.
3. Repo -> Actions tab -> "Football data" -> **Run workflow** (once). After that it refreshes every 15 minutes by itself.
4. Open the app twice. Football -> Schedule shows a "Sources: Server ..." line when it is working.

Local test: `python scripts/fetch_football.py eng.1`
