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
# 9. Set Up HiveMQ Cloud MQTT Broker
#
#    The project is configured to use HiveMQ Cloud's free tier:
#
#    Step 1: Create Account
#      - Go to https://www.hivemq.com/mqtt-cloud/
#      - Sign up for a free account
#
#    Step 2: Create Cluster
#      - In HiveMQ Cloud dashboard, click "Create Cluster"
#      - Choose "Serverless" plan (free)
#      - Select region (e.g., EU Frankfurt)
#      - Cluster will be ready in ~2 minutes
#
#    Step 3: Get Connection Details
#      - Go to your cluster page
#      - Copy the "URL" (e.g., 2914c0be9c734613b0daf92f36937109.s1.eu.hivemq.cloud)
#      - Note the "Port (TLS)" value: 8883
#
#    Step 4: Create Access Credentials
#      - In cluster dashboard, go to "Access Management"
#      - Click "Create Credentials"
#      - Save the username and password (you won't see the password again!)
#
#    Step 5: Configure Railway Environment Variables
#      - In Railway backend service settings, add:
#          MQTT_HOST = 2914c0be9c734613b0daf92f36937109.s1.eu.hivemq.cloud
#          MQTT_PORT = 8883
#          MQTT_USERNAME = your_hivemq_username
#          MQTT_PASSWORD = your_hivemq_password
#          MQTT_USE_TLS = true
#
#      - In Railway simulator service settings, add the same variables:
#          MQTT_HOST = (same as backend)
#          MQTT_PORT = 8883
#          MQTT_USERNAME = (same as backend)
#          MQTT_PASSWORD = (same as backend)
#          MQTT_USE_TLS = true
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
