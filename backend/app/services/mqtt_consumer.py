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
            async with aiomqtt.Client(
                hostname=settings.mqtt_host,
                port=settings.mqtt_port,
            ) as client:
                await client.subscribe("port/jnpt/+/+/telemetry")
                logger.info("MQTT consumer connected and subscribed")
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
