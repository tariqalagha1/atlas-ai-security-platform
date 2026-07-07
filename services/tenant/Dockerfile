FROM node:20-alpine
WORKDIR /app
RUN apk add --no-cache wget
COPY package.json ./
RUN npm install --production --ignore-scripts
COPY . .
EXPOSE 4002
CMD ["node", "index.js"]
