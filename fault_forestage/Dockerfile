FROM node:22-alpine AS deps
WORKDIR /app
COPY package.json package-lock.json* ./
RUN npm install

FROM node:22-alpine AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
ARG NEXT_PUBLIC_INCIDENT_API_URL=/incident-api
ARG NEXT_PUBLIC_FAULT_AGENT_URL=/fault-agent
ENV NEXT_PUBLIC_INCIDENT_API_URL=$NEXT_PUBLIC_INCIDENT_API_URL
ENV NEXT_PUBLIC_FAULT_AGENT_URL=$NEXT_PUBLIC_FAULT_AGENT_URL
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine AS runtime
COPY --from=builder /app/out /usr/share/nginx/html
EXPOSE 8080
