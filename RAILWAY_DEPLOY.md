# Railway Deployment Guide
# ========================
# 
# This project is configured for deployment on Railway.app
# 
# Architecture:
#   Frontend (React) → Backend (FastAPI) → PostgreSQL + Redis + MQTT
#
# DEPLOYMENT STEPS:
#
# 1. Create GitHub Repository
#    - cd D:\projects\tracking
#    - git init && git add . && git commit -m "Initial commit"
#    - git remote add origin <your-repo-url>
#    - git push -u origin main
#
# 2. Create Railway Project
#    - Go to https://railway.app
#    - Sign up / Login
#    - Click "New Project" → "Deploy from GitHub repo"
#    - Select your repository
#
# 3. Add PostgreSQL Database
#    - In Railway dashboard, click "+ New" → "Database" → "Add PostgreSQL"
#    - Railway auto-provisions the database and sets DATABASE_URL
#
# 4. Add Redis
#    - Click "+ New" → "Data" → "Redis"
#    - Railway auto-provisions Redis and sets REDIS_URL
#
# 5. Deploy Backend
#    - Click "+ New" → "GitHub Repo"
#    - In service settings, set "Root Directory" to: backend
#    - Railway will read backend/railway.toml automatically
#    - Set environment variables:
#        DATABASE_URL = (from PostgreSQL service variables)
#        REDIS_URL = (from Redis service variables)
#        MQTT_HOST = your_mqtt-broker-url
#        MQTT_PORT = 8883
#
# 6. Deploy Frontend
#    - Click "+ New" → "GitHub Repo"
#    - In service settings, set "Root Directory" to: frontend
#    - Railway will read frontend/railway.toml automatically
#    - Set environment variables:
#        VITE_API_URL = https://your-backend-url.railway.app/api
#        VITE_WS_URL = wss://your-backend-url.railway.app/ws
#
# 7. Wire Services Together
#    - Railway auto-links services on the same project via internal DNS
#    - Backend can reach PostgreSQL and Redis via service variables
#    - Frontend reaches Backend via the public Railway domain
#
# 8. Database Migration (One-time)
#    - After PostgreSQL is up, click on the PostgreSQL service
#    - Go to "Data" tab → "Connect" → copy the connection string
#    - Run init scripts locally:
#        psql <connection-string> -f database/init/001_create_tables.sql
#        psql <connection-string> -f database/init/002_create_indexes.sql
#
# 9. Set Up MQTT Broker (Free Options)
#    Option A: HiveMQ Cloud - https://www.hivemq.com/mqtt-cloud/
#      - Create free account
#      - Create cluster
#      - Get broker URL and credentials
#    Option B: EMQX Cloud - https://www.emqx.com/en/cloud
#      - Create free serverless account
#      - Get deployment URL and credentials
#
# ENVIRONMENT VARIABLES:
#
# Backend:
#   DATABASE_URL    - PostgreSQL connection string (from Railway)
#   REDIS_URL       - Redis connection string (from Railway)
#   MQTT_HOST       - Your MQTT broker hostname
#   MQTT_PORT       - 8883 (TLS port for cloud MQTT)
#
# Frontend:
#   VITE_API_URL    - https://backend-service.railway.app/api
#   VITE_WS_URL     - wss://backend-service.railway.app/ws
#
# COST ESTIMATE:
#   PostgreSQL  - ~$5/month (Railway gives $5 free credits/month)
#   Redis       - ~$2/month
#   Backend     - ~$5/month
#   Frontend    - ~$2/month
#   MQTT        - Free (HiveMQ Cloud free tier)
#   Total: ~$14/month (minus $5 free credits = ~$9/month)
