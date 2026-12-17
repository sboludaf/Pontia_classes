FROM nginx:1.27-alpine
COPY index.html app.js style.css tokens.css base.css /usr/share/nginx/html/
ARG NGINX_CONFIG=default.conf.template
COPY ${NGINX_CONFIG} /etc/nginx/templates/default.conf.template
EXPOSE 80
