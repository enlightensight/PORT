FROM node:20-alpine AS build

WORKDIR /app

COPY package.json package-lock.json* ./
RUN npm ci --no-cache

COPY . .
RUN npm run build

# Verify build output
RUN ls -la /app/dist && test -f /app/dist/index.html

FROM nginx:alpine
COPY default.conf.template /etc/nginx/templates/default.conf.template
COPY --from=build /app/dist /usr/share/nginx/html

# Verify nginx has files
RUN ls -la /usr/share/nginx/html && test -f /usr/share/nginx/html/index.html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
