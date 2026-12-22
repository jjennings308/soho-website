# Reference copy of /etc/nginx/sites-available/sohopittsburgh.com on the VPS, taken 2026-12-08; basic auth removed
# at the cutover, 2026-12-09.
# The server's file is the live one; see deploy/README.md for how changes go up.

# Production: sohopittsburgh.com (public since the cutover, 2026-12-09)

# Content-hashed static files (name.<12 hex>.ext, written by collectstatic) never change under their name, so
# browsers may keep them a year. Unhashed copies (collectstatic keeps the originals, and panel image
# fallbacks name them) get no header, as before. SEO audit 2026-12-22. A map sits outside server{} and
# its variable name must be unique across site files, hence the soho_ prefix.
map $uri $soho_static_cache {
    default "";
    "~\.[0-9a-f]{12}\.[A-Za-z0-9]+$" "public, max-age=31536000, immutable";
}

server {
    listen 443 ssl;
    server_name sohopittsburgh.com;
    client_max_body_size 20M;

    ssl_certificate     /etc/letsencrypt/live/sohopittsburgh.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/sohopittsburgh.com/privkey.pem;
    include /etc/letsencrypt/options-ssl-nginx.conf;
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;

    location /.well-known/acme-challenge/ {
        root /var/www/soho;
        auth_basic off;
    }

    location /static/ {
        alias /var/www/soho/staticfiles/;
        add_header Cache-Control $soho_static_cache always;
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
}

# www → apex
server {
    listen 443 ssl;
    server_name www.sohopittsburgh.com;

    ssl_certificate     /etc/letsencrypt/live/sohopittsburgh.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/sohopittsburgh.com/privkey.pem;
    include /etc/letsencrypt/options-ssl-nginx.conf;
    ssl_dhparam /etc/letsencrypt/ssl-dhparams.pem;

    return 301 https://sohopittsburgh.com$request_uri;
}

# http → https apex (cert renewals still answered on port 80)
server {
    listen 80;
    server_name sohopittsburgh.com www.sohopittsburgh.com;

    location /.well-known/acme-challenge/ {
        root /var/www/soho;
    }

    location / {
        return 301 https://sohopittsburgh.com$request_uri;
    }
}
