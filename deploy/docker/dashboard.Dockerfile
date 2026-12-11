# Multi-stage production Dockerfile for PylosAI Admin Dashboard
FROM node:22-alpine AS builder

RUN corepack enable && corepack prepare pnpm@10.6.5 --activate
WORKDIR /app

COPY apps/dashboard/package.json apps/dashboard/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile

COPY apps/dashboard/ ./
RUN pnpm build

FROM node:22-alpine AS runtime

RUN addgroup -S nextjs && adduser -S nextjs -G nextjs
WORKDIR /app

COPY --from=builder /app/package.json ./package.json
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/node_modules ./node_modules

ENV NODE_ENV=production \
    PORT=3000

USER nextjs
EXPOSE 3000

CMD ["npx", "next", "start", "-p", "3000"]
