# Streamlit dashboard for Cloud Run. MDB_URI comes from Secret Manager at deploy time (never baked in).
FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY streamlit_app.py .
COPY static/ static/
ENV PORT=8080
CMD streamlit run streamlit_app.py --server.port=${PORT} --server.address=0.0.0.0 \
    --server.headless=true --browser.gatherUsageStats=false
