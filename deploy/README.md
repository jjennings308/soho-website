# deploy/

Reference copies of the server configuration that isn't deployed by `scripts/deploy.sh`.

| Copy | Lives on the VPS at |
|---|---|
| `nginx/sohopittsburgh.com` | `/etc/nginx/sites-available/sohopittsburgh.com` |
| `nginx/soho.tazcomputer.com` | `/etc/nginx/sites-available/soho.tazcomputer.com` |

**The server's files are the live ones.** These copies record what's there so a change can be reviewed in a pull
request and the server rebuilt if needed.

To change nginx:

1. Edit the copy here and open a pull request.
2. After it merges and is released (so `/var/www/soho` has it), James copies it into place, checks it and reloads:
   ```bash
   cd /var/www/soho && sudo cp deploy/nginx/<file> /etc/nginx/sites-available/<file>
   sudo nginx -t && sudo systemctl reload nginx
   ```
3. If certbot or a hand edit changes a file on the server, copy it back here in the same way, so the two match.

Never put secrets here: the `.htpasswd` file, certificates and keys stay on the server; only their paths appear.
