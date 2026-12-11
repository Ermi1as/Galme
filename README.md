# Galmee football data (GitHub Action)

1. Upload everything in this zip to the root of your GitHub Pages repo (keep the `.github`, `scripts` and `data` folders).
2. Repo -> Settings -> Actions -> General -> Workflow permissions -> **Read and write permissions** -> Save.
3. Repo -> Actions tab -> "Football data" -> **Run workflow** (once). After that it refreshes every 15 minutes by itself.
4. Open the app twice. Football -> Schedule shows a "Sources: Server ..." line when it is working.

Local test: `python scripts/fetch_football.py eng.1`

## Updating the Ethiopian Premier League table

Edit `data/football/eth-table.json` (this works in the GitHub web editor). Add one line per finished match to `results` and change `asOf`:

    "asOf": "12 Dec 2026",
    "results": [
      "CBE SA 2-1 Halaba City",
      "Hawassa City 0-0 EEPCO"
    ]

(The scores above are only examples.)

- Home team first. Use the team names as written in `table`.
- The table already includes matches up to 10 Dec 2026, so add only later ones.
- Put a comma between lines, none after the last.
- When uploading a new app zip, keep your edited copy of this file.

## Club logos

The app searches TheSportsDB and Wikipedia for missing logos. Clubs without one show their initials. To set a logo yourself, put the picture in `data/football/logos/` and list it in `eth-table.json`:

    "logos": { "Adama City": "data/football/logos/adama.png" }
