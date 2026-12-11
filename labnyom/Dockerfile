# Lábnyom – opcionális kiszolgálás nginx-szel (a termék maga egyetlen HTML fájl, telepítés nélkül fut).
# Build lépés: a dist/Labnyom.html-t a node build.js állítja elő (node_modules-ból inline-ol mindent).
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev
COPY build.js ./
COPY src ./src
COPY vendor ./vendor
COPY dev/mock_engine.js ./dev/mock_engine.js
COPY data ./data
COPY assets ./assets
RUN node build.js

FROM nginx:1.27-alpine
# index.html = letöltő oldal, Labnyom.html = az alkalmazás, Labnyom.zip = e-mailhez/pendrive-ra
COPY --from=build /app/dist/index.html /app/dist/Labnyom.html /app/dist/Labnyom.zip /usr/share/nginx/html/
EXPOSE 80
