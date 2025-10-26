FROM node:20-alpine AS build

WORKDIR /app

COPY frontend/package*.json ./
RUN npm install

COPY frontend /app
RUN npm run build

FROM node:20-alpine AS runtime
WORKDIR /app
COPY --from=build /app /app
ENV HOST=0.0.0.0 PORT=4173
EXPOSE 4173
CMD ["npm", "run", "preview", "--", "--host", "0.0.0.0", "--port", "4173"]
