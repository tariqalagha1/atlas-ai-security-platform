FROM node:20-alpine
WORKDIR /app
RUN apk add --no-cache wget
COPY . .
EXPOSE 4103
CMD ["node", "index.js"]
