FROM python:3.12-slim
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV NAFES_DATA=/data NAFES_SECURE_COOKIE=1 NODE_ROLE=central
VOLUME /data
EXPOSE 8080
CMD  sh -c "(printf 'Nafes2026\nNafes2026\n' | python scripts/create_admin.py --username admin || true) && exec gunicorn -w 1 --threads 4 -b 0.0.0.0:8080 nafes.wsgi:app"
