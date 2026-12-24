FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt requirements-extra.txt ./
RUN pip install --no-cache-dir -r requirements.txt -r requirements-extra.txt
COPY server.py ai.py match.py cluster.py push.py generate_vapid.py index.html manifest.webmanifest sw.js icon.svg icon-192.png icon-512.png ./
ENV DB=/data/match.db PORT=8080
VOLUME /data
EXPOSE 8080
CMD ["python","-u","server.py"]
