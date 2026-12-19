FROM python:3.13-slim AS local
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /service
COPY research/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 -m service && mkdir /data && chown service /data
COPY research/*.py research/catalog.json ./
COPY research/data/category-keywords.json research/data/categories.json ./data/
USER service
CMD ["python","-m","uvicorn","service:api","--host","0.0.0.0","--port","8766","--workers","1","--no-access-log","--proxy-headers","--forwarded-allow-ips=172.29.71.2"]

# The Fly volume is mounted as root after the image is built.
FROM local AS fly
USER root
ENTRYPOINT ["python","-c","import os,sys; os.makedirs('/data/state',exist_ok=True); os.chown('/data/state',10001,10001); os.setgroups([]); os.setgid(10001); os.setuid(10001); os.execvp(sys.argv[1],sys.argv[1:])"]
CMD ["python","-m","uvicorn","service:api","--host","0.0.0.0","--port","8766","--workers","1","--no-access-log","--no-proxy-headers"]

FROM local AS compose
