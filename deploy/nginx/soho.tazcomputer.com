# Reference copy of /etc/nginx/sites-available/soho.tazcomputer.com on the VPS, taken 2026-12-08.
# The server's file is the live one; see deploy/README.md for how changes go up.
# Today this serves production; in Phase 3 of docs/plans/production-cutover.md it moves to the staging socket and
# gains add_header X-Robots-Tag "noindex, nofollow" always;

server {
    server_name soho.tazcomputer.com;
    client_max_body_size 20M;

    location /.well-known/acme-challenge/ {
        root /var/www/soho;
        auth_basic off;
    }

    location /static/ {
        alias /var/www/soho/staticfiles/;
    }

    location /media/ {
        alias /var/www/soho/media/;
        auth_basic off;
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    listen 443 ssl; # managed by Certbot
    ssl_certificate /etc/letsencrypt/live/soho.tazcomputer.com/fullchain.pem; # managed by Certbot
    ssl_certificate_key /etc/letsencrypt/live/soho.tazcomputer.com/privkey.pem; # managed by Certbot
    include /etc/letsencrypt/options-ssl-nginx.conf; # managed by Certbot
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem; # managed by Certbot
    auth_basic "SoHo Staff Preview";
    auth_basic_user_file /etc/nginx/.htpasswd;
}

server {
    if ($host = soho.tazcomputer.com) {
        return 301 https://$host$request_uri;
    } # managed by Certbot

    listen 80;
    server_name soho.tazcomputer.com;
    return 404; # managed by Certbot
}
