FROM node:22-alpine
WORKDIR /app
COPY . .
WORKDIR /app/packages/agentpay-guard
EXPOSE 8787 8788
ENV MICHAEL_UI_PORT=8788
ENV MICHAEL_PROXY_PORT=8787
CMD ["node", "--experimental-strip-types", "demo/michael-admin-demo.ts"]
