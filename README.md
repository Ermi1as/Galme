# Bookkeeping Ledger (Galmee) – PWA

## Files
- index.html – the full app
- sw.js – service worker (offline, sync, widget)
- manifest.json – install/PWA settings
- icon-*.png, screenshot-*.png – icons and store screenshots
- widgets/ – Windows widget data
- .well-known/assetlinks.json – only for the Android TWA build (edit first)
- _headers – no-cache rules for Netlify / Cloudflare Pages

## Run locally (do NOT double-click index.html – service workers need http)
    python -m http.server 8080
then open http://localhost:8080

## Deploy (https required)
Upload the whole folder (keep the folder structure) to Netlify, Vercel,
Cloudflare Pages or your own hosting, at the domain ROOT.
Check https://yourdomain/sw.js and /manifest.json open in the browser.

## Android app with working fingerprint
Fingerprint lock was removed; PIN Lock protects the app on every device.

## After updating files
Change CACHE_NAME in sw.js (e.g. v55) so users receive the update.

## Share this App (APK)
Put your APK in the same folder as index.html and name it exactly  galmee.apk
(the file name is set by APK_FILE in index.html). The Share button then
shares that file where the phone allows it, otherwise it shares the link to it.
Without galmee.apk, it shares the link to the website instead.

## Check for Updates
Compares the live sw.js version with APP_BUILD inside index.html. If the server
is newer it shows what is new (from changelog.json) and refreshes the whole app:
it removes the service worker and stored files, then reloads from the server.
If already up to date it offers to refresh the app anyway.

To publish an update:
1. Change CACHE_NAME in sw.js (for example 'bookkeeping-ledger-v76')
2. Change APP_BUILD in index.html to the same number ('v76')
3. Add an entry for v76 to changelog.json (list of short change notes)
4. Upload all files.

## Search, filter and statement (Budget tab)
Search bar above the Budget list opens Search & Statement: search by account,
category, note, amount or type; filter by date (30/60/90/180 days, all time or
custom), type, account and category. Download the result as a CSV statement
(opens in Excel/Sheets) or use PDF / Print. The download icon next to the search
bar downloads the last 30 days of all records in one tap.

## Backup and Restore (Settings)
Backup downloads a .csv with the columns ID, Type, Account, Category, Note, Amount,
EthiopianDate, ISODate (opens correctly in Excel, including Ethiopic text). Restore reads
this file and the older format without the Account column, asks for confirmation, then
replaces the current records.

## Reports
Daily = today, Weekly = last 7 days, Monthly = last 30 days, Yearly = last 365 days.
