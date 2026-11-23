FROM node:22-alpine AS build
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
ARG VITE_SITE_URL=https://www.example.com
ARG PRERENDER_API=http://api:8000/api/v1
ENV VITE_SITE_URL=$VITE_SITE_URL PRERENDER_API=$PRERENDER_API
# If the API is unreachable at build time, static pages still render; dynamic pages are added on the next build.
RUN npm run build

FROM nginx:1.27-alpine
COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY proxy_params_piq /etc/nginx/proxy_params_piq
COPY security_headers_piq /etc/nginx/security_headers_piq
EXPOSE 80
