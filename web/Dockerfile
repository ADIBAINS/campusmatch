FROM node:24.13.0-bookworm-slim AS build
WORKDIR /app
ARG INTERNAL_API_URL=http://api:8000
ARG NEXT_PUBLIC_BUILD_REVISION=unknown
ENV INTERNAL_API_URL=${INTERNAL_API_URL} NEXT_PUBLIC_BUILD_REVISION=${NEXT_PUBLIC_BUILD_REVISION} NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci
COPY app ./app
COPY next.config.ts tsconfig.json ./
RUN npm run build && npm prune --omit=dev

FROM node:24.13.0-bookworm-slim
WORKDIR /app
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1
COPY --from=build --chown=node:node /app ./
USER node
EXPOSE 3000
CMD ["npm", "run", "start", "--", "--hostname", "0.0.0.0"]
