# ---------- dev: Vite dev server with hot reload ----------
FROM node:26-alpine AS dev
WORKDIR /app
RUN chown node:node /app
USER node
COPY --chown=node:node package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY --chown=node:node . .
EXPOSE 5173
CMD ["npm", "run", "dev"]

# ---------- build: type-check and produce static files ----------
FROM dev AS build
RUN npm run build
# Output in /app/dist is served by Caddy in production (added in a later step)
