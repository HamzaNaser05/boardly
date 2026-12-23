# The web app and the proxy in a container. Used by docker-compose.yml with `--profile app`.

# Step 1: build the pages. Node.js is only needed here.
FROM node:22-alpine AS build
WORKDIR /app
# The libraries first, so a change in the code does not install them again.
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

# Step 2: the final image has only nginx and the finished files.
FROM nginx:1.30-alpine
# The newest security fixes for the system packages. The base image can be some weeks old.
RUN apk upgrade --no-cache
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
