FROM node:22-slim

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

EXPOSE 5173
# --host i ovde, da server ostane dostupan i ako se podešavanje ponovo učita bez njega.
CMD ["npm", "run", "dev", "--", "--host"]
