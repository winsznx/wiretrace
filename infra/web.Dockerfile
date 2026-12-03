# Wiretrace web workbench (Next.js standalone output). Docs are rendered from /app/docs.
FROM node:24-slim AS build
RUN corepack enable
WORKDIR /src
COPY package.json pnpm-workspace.yaml pnpm-lock.yaml ./
COPY apps/web/package.json apps/web/package.json
RUN pnpm install --frozen-lockfile
COPY apps/web apps/web
COPY docs docs
# Rewrites are resolved at build time, so the API address is a build argument.
ARG API_INTERNAL_URL=http://api:8000
ENV API_INTERNAL_URL=$API_INTERNAL_URL
RUN pnpm --filter @wiretrace/web build

FROM node:24-slim
ENV NODE_ENV=production PORT=3000 HOSTNAME=0.0.0.0 WIRETRACE_DOCS_DIR=/app/docs
WORKDIR /app
COPY --from=build /src/apps/web/.next/standalone ./
COPY --from=build /src/apps/web/.next/static ./apps/web/.next/static
COPY --from=build /src/docs ./docs
USER node
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
