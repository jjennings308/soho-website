# soho.tazcomputer.com as STAGING: /etc/nginx/sites-available/soho.tazcomputer.com on the VPS from the cutover
# plan's Phase 3, step 6 (until then the server's file still serves production; its 2026-12-08 copy is in git
# history). The server's file is the live one; see deploy/README.md for how changes go up.
#
# Staging (/var/www/soho-staging, Gunicorn on 127.0.0.1:8001): basic auth on everything, media included, and
# noindex on every response (the app sends it too, NoIndexMiddleware).

server {
    server_name soho.tazcomputer.com;
    client_max_body_size 20M;

    auth_basic "SoHo Staging";
    auth_basic_user_file /etc/nginx/.htpasswd;
    add_header X-Robots-Tag "noindex, nofollow" always;

    location /.well-known/acme-challenge/ {
        root /var/www/soho-staging;
        auth_basic off;
    }

    location /static/ {
        alias /var/www/soho-staging/staticfiles/;
    }

    location /media/ {
        alias /var/www/soho-staging/media/;
    }

    location / {
        proxy_pass http://127.0.0.1:8001;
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
}

server {
    if ($host = soho.tazcomputer.com) {
        return 301 https://$host$request_uri;
    } # managed by Certbot

    listen 80;
    server_name soho.tazcomputer.com;
    return 404; # managed by Certbot
}
