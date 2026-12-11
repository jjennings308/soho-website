# deploy/

Reference copies of the server configuration that isn't deployed by `scripts/deploy.sh`.

| Copy | Lives on the VPS at |
|---|---|
| `nginx/sohopittsburgh.com` | `/etc/nginx/sites-available/sohopittsburgh.com` |
| `nginx/soho.tazcomputer.com` | `/etc/nginx/sites-available/soho.tazcomputer.com` (staging; until Phase 3 step 6 of the cutover plan the server's file still serves production) |
| `systemd/soho.service` | `/etc/systemd/system/soho.service` (production Gunicorn, `127.0.0.1:8000`) |
| `systemd/soho-staging.service` | `/etc/systemd/system/soho-staging.service` (staging Gunicorn, `127.0.0.1:8001`) |
| `systemd/soho-purge-unconfirmed.service` and `.timer` | `/etc/systemd/system/` (production only: deletes mailing-list sign-ups never confirmed within 7 days, daily at 04:15) |

**The server's files are the live ones.** These copies record what's there so a change can be reviewed in a pull
request and the server rebuilt if needed.

To change nginx or a systemd unit:

1. Edit the copy here and open a pull request.
2. After it merges and is released (so `/var/www/soho` has it), James copies it into place, checks it and reloads:
   ```bash
   cd /var/www/soho && sudo cp deploy/nginx/<file> /etc/nginx/sites-available/<file>
   sudo nginx -t && sudo systemctl reload nginx
   ```
   For a systemd unit:
   ```bash
   cd /var/www/soho && sudo cp deploy/systemd/<file> /etc/systemd/system/<file>
   sudo systemctl daemon-reload
   sudo systemctl restart <file>              # or, the first time: sudo systemctl enable --now <file>
   ```
   For the purge timer, the first time (after it is released): copy both files, then
   `sudo systemctl daemon-reload && sudo systemctl enable --now soho-purge-unconfirmed.timer`. Check it with
   `systemctl list-timers soho-purge-unconfirmed.timer`, a trial run with
   `sudo -u www-data /var/www/soho/.venv/bin/python manage.py purge_unconfirmed_members` (dry run, counts only) and
   the history with `journalctl -u soho-purge-unconfirmed`.
3. If certbot or a hand edit changes a file on the server, copy it back here in the same way, so the two match.

Never put secrets here: the `.htpasswd` file, certificates and keys stay on the server; only their paths appear.
