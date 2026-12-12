# Спільна частина для HTTP (80) і HTTPS (443) серверів.

add_header X-Content-Type-Options "nosniff" always;
add_header X-Frame-Options "DENY" always;
add_header Referrer-Policy "no-referrer" always;

# Healthcheck самого Nginx (використовується в docker-compose)
location = /nginx-health {
    access_log off;
    default_type text/plain;
    return 200 "ok\n";
}

# Метрики читає лише Prometheus всередині мережі Docker — назовні не віддаємо
location = /metrics {
    return 403;
}

location / {
    proxy_pass http://web:5000;
    proxy_set_header Host              $host;
    proxy_set_header X-Real-IP         $remote_addr;
    proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
}
