FROM node:22-bookworm-slim

WORKDIR /app/ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci

COPY ui ./
COPY docker/ui.vite.config.ts ./vite.config.docker.ts

EXPOSE 5173
CMD [
  "npm", "run", "dev", "--",
  "--host", "0.0.0.0",
  "--port", "5173",
  "--config", "vite.config.docker.ts"
]