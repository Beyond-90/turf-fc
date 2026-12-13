# Used by Hugging Face Spaces (Docker SDK). Streamlit listens on 7860, the port Spaces expects.
FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN useradd -m -u 1000 user
WORKDIR /home/user/app
COPY --chown=user requirements.txt .
RUN pip install -r requirements.txt
COPY --chown=user . .
USER user
EXPOSE 7860
# CORS/XSRF protection are relaxed only because Spaces serves the app inside an iframe on hf.co; the app has no file uploads.
CMD ["streamlit", "run", "app.py", "--server.port=7860", "--server.address=0.0.0.0", "--server.headless=true", \
     "--server.enableCORS=false", "--server.enableXsrfProtection=false", "--browser.gatherUsageStats=false"]
