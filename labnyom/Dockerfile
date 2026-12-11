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
RUN node build.js

FROM nginx:1.27-alpine
COPY --from=build /app/dist/Labnyom.html /usr/share/nginx/html/index.html
COPY --from=build /app/dist/Labnyom.html /usr/share/nginx/html/Labnyom.html
EXPOSE 80
