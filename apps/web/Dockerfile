# syntax=docker/dockerfile:1
FROM node:26-slim AS deps
RUN corepack enable
WORKDIR /app
COPY package.json pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

FROM node:26-slim AS build
RUN corepack enable
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ENV NEXT_TELEMETRY_DISABLED=1
# API location is read at build time for the /api rewrite.
ARG OPSPILOT_API_URL=http://api:8000
ENV OPSPILOT_API_URL=$OPSPILOT_API_URL
RUN pnpm build

FROM node:26-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 PORT=3000 HOSTNAME=0.0.0.0
RUN useradd --create-home --uid 10001 opspilot
COPY --from=build --chown=opspilot:opspilot /app/.next/standalone ./
COPY --from=build --chown=opspilot:opspilot /app/.next/static ./.next/static
COPY --from=build --chown=opspilot:opspilot /app/public ./public
USER opspilot
EXPOSE 3000
CMD ["node", "server.js"]
