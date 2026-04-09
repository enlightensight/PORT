import json
import logging
import asyncio

import aiomqtt

from app.config import settings
from app.services.tracking_engine import process_telemetry

logger = logging.getLogger(__name__)


async def start_mqtt_consumer():
    """Subscribe to MQTT telemetry topic and process messages."""
    while True:
        try:
            # Build TLS configuration if enabled
            client_kwargs = {
                "hostname": settings.mqtt_host,
                "port": settings.mqtt_port,
            }
            
            # Add authentication if credentials are provided
            if settings.mqtt_username and settings.mqtt_password:
                client_kwargs["username"] = settings.mqtt_username
                client_kwargs["password"] = settings.mqtt_password
            
            # Add TLS configuration if enabled
            if settings.mqtt_use_tls:
                import ssl
                tls_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                tls_context.check_hostname = False
                tls_context.verify_mode = ssl.CERT_NONE
                client_kwargs["tls_context"] = tls_context
            
            async with aiomqtt.Client(**client_kwargs) as client:
                await client.subscribe("port/jnpt/+/+/telemetry")
                logger.info(f"MQTT consumer connected to {settings.mqtt_host}:{settings.mqtt_port} (TLS: {settings.mqtt_use_tls})")
                async for message in client.messages:
                    logger.info(f"Received MQTT message on topic: {message.topic}")
                    try:
                        payload = json.loads(message.payload.decode())
                        await process_telemetry(payload)
                    except json.JSONDecodeError:
                        logger.warning(f"Invalid JSON from MQTT: {message.payload}")
                    except Exception as e:
                        logger.error(f"Error processing telemetry: {e}")
        except aiomqtt.MqttError as e:
            logger.warning(f"MQTT connection lost: {e}. Reconnecting in 3s...")
            await asyncio.sleep(3)
        except Exception as e:
            logger.error(f"MQTT consumer error: {e}. Retrying in 5s...")
            await asyncio.sleep(5)
