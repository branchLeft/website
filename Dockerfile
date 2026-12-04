# syntax=docker/dockerfile:1.7

FROM node:26.14.0-alpine@sha256:0b8e30cad39525bc7475b098af04fae90f37a981945a51bc129288087ec9129f AS base
ENV CI=true
# The base's zlib 1.3.2 carries CVE-2026-4738 (critical); 1.4-r0 is the alpine 3.24 fix.
RUN apk add --no-cache zlib=1.4-r0
# npm and pnpm move together: the npm bundled with node and the pnpm release each
# carry undici, tar and brace-expansion versions with published fixes. The pnpm
# release is read from package.json packageManager in dependencies-env, not repeated here.
RUN npm install --global npm@12.2.2
WORKDIR /app

FROM base AS dependencies-env
COPY package.json pnpm-lock.yaml pnpm-workspace.yaml .npmrc ./
RUN PNPM_VERSION=$(node -p "const p=require('./package.json').packageManager; if(!/^pnpm@\d+\.\d+\.\d+$/.test(p)) throw new Error('packageManager must pin pnpm: '+p); p.slice(5)") \
    && npm install --global pnpm@"$PNPM_VERSION"
# pnpm refuses to expand ${NODE_AUTH_TOKEN} from a project-level .npmrc (it's
# committed to this public repo, so pnpm won't trust env expansion there —
# see the warning at https://pnpm.io/npmrc). Put the auth line in the user
# config instead, exactly as CLAUDE.md instructs contributors to for local
# dev. Only the literal placeholder is written to this layer, never the token.
RUN echo '//npm.pkg.github.com/:_authToken=${NODE_AUTH_TOKEN}' >> /root/.npmrc
RUN --mount=type=secret,id=node_auth_token \
    NODE_AUTH_TOKEN=$(cat /run/secrets/node_auth_token) pnpm install --frozen-lockfile

FROM dependencies-env AS production-dependencies-env
RUN --mount=type=secret,id=node_auth_token \
    NODE_AUTH_TOKEN=$(cat /run/secrets/node_auth_token) pnpm install --frozen-lockfile --prod

FROM dependencies-env AS build-env
COPY . .
RUN pnpm build

FROM base
COPY --chown=node:node package.json ./
COPY --chown=node:node --from=production-dependencies-env /app/node_modules ./node_modules
COPY --chown=node:node --from=build-env /app/build ./build
# Plain Node, outside the Vite build: the website-metrics Compose service
# (deploy/compose.yml) overrides CMD to run server/metrics-server.mjs from
# this same image instead of react-router-serve.
COPY --chown=node:node server ./server
# Named volumes copy ownership only from a directory that exists in the image.
# Without this, the counter volume is root-owned and the app (USER 1000:1000) cannot
# write the contact-form failure counter.
RUN mkdir -p /var/lib/branchleft/metrics && chown node:node /var/lib/branchleft/metrics
# Numeric UID: the node image's `node` user is 1000 (CON-4 needs a numeric USER).
USER 1000:1000
# The app listens on PORT (8080 in deploy/compose.yml). The metrics service
# overrides the healthcheck in Compose, since it does not serve the app port.
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
  CMD wget -q -O /dev/null "http://127.0.0.1:${PORT:-8080}/" || exit 1
CMD ["node_modules/.bin/react-router-serve", "build/server/index.js"]
