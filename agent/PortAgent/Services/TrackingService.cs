using PortAgent.Buffer;
using PortAgent.Config;
using PortAgent.Gps;
using PortAgent.Models;
using PortAgent.Mqtt;

namespace PortAgent.Services;

/// <summary>
/// Main tracking loop: receives GPS fixes, applies filters, and publishes
/// telemetry via MQTT or buffers to offline storage. Handles adaptive publish
/// rates based on vehicle movement state.
/// </summary>
public class TrackingService
{
    private readonly AgentConfig _config;
    private readonly IGpsProvider _gps;
    private readonly MqttPublisher _mqtt;
    private readonly OfflineBuffer _buffer;

    private DateTimeOffset _lastPublishTime = DateTimeOffset.MinValue;
    private bool _mqttConnected;
    private bool _isDrainingBuffer;
    private long _fixesReceived;
    private long _fixesPublished;

    public TrackingService(AgentConfig config, IGpsProvider gps,
        MqttPublisher mqtt, OfflineBuffer buffer)
    {
        _config = config;
        _gps = gps;
        _mqtt = mqtt;
        _buffer = buffer;
    }

    public async Task RunAsync(CancellationToken ct)
    {
        Log.Info("TRACK", $"Starting TrackingService for {_config.VehicleId} ({_config.VehicleType})");
        Log.Info("TRACK", $"MQTT topic: {_config.MqttTopic}");
        Log.Info("TRACK", $"GPS provider: {_config.GpsProvider}");
        Log.Info("TRACK", $"Moving interval: {_config.MovingPublishIntervalMs}ms, Idle interval: {_config.IdlePublishIntervalMs}ms");

        // Wire MQTT connection events
        _mqtt.OnConnected += () =>
        {
            _mqttConnected = true;
            Log.Info("TRACK", "MQTT online — draining offline buffer");
            _ = DrainBufferAsync(ct);
        };

        _mqtt.OnDisconnected += () =>
        {
            _mqttConnected = false;
            Log.Warn("TRACK", "MQTT offline — buffering to disk");
            _ = ReconnectAsync(ct);
        };

        // Wire GPS
        _gps.OnFixReceived += fix => _ = HandleFixAsync(fix, ct);

        // Connect MQTT (with retry)
        await _mqtt.ConnectWithRetryAsync(ct);

        // Start GPS
        await _gps.StartAsync(ct);

        Log.Info("TRACK", "TrackingService running");

        // Periodic maintenance loop
        try
        {
            while (!ct.IsCancellationRequested)
            {
                await Task.Delay(TimeSpan.FromMinutes(1), ct);

                // Cleanup old buffer entries
                _buffer.CleanupOldFixes(TimeSpan.FromHours(24));

                var buffered = _buffer.GetBufferedCount();
                Log.Info("TRACK",
                    $"Stats: fixes_rx={_fixesReceived}, fixes_pub={_fixesPublished}, " +
                    $"buffered={buffered}, mqtt={(_mqttConnected ? "UP" : "DOWN")}");
            }
        }
        catch (OperationCanceledException) { }

        Log.Info("TRACK", "TrackingService stopping...");
        await _gps.StopAsync();
        await _mqtt.DisconnectAsync();
    }

    private async Task HandleFixAsync(GpsFix fix, CancellationToken ct)
    {
        try
        {
            Interlocked.Increment(ref _fixesReceived);

            // Discard poor quality fixes
            if (fix.Hdop > _config.HdopThreshold) return;

            // Adaptive publish rate
            bool isMoving = fix.SpeedKmh > _config.MovingSpeedThreshold;
            int intervalMs = isMoving ? _config.MovingPublishIntervalMs : _config.IdlePublishIntervalMs;
            var elapsed = DateTimeOffset.UtcNow - _lastPublishTime;
            if (elapsed.TotalMilliseconds < intervalMs) return;

            // Build telemetry
            var message = new TelemetryMessage
            {
                VehicleId = _config.VehicleId,
                Timestamp = fix.Timestamp.ToUnixTimeMilliseconds(),
                Latitude = fix.Latitude,
                Longitude = fix.Longitude,
                Heading = fix.Heading,
                Speed = fix.SpeedKmh,
                Accuracy = fix.Hdop
            };
            var json = message.ToJson();

            if (_mqttConnected && !_isDrainingBuffer)
            {
                try
                {
                    await _mqtt.PublishAsync(_config.MqttTopic, json, ct);
                    Interlocked.Increment(ref _fixesPublished);
                    _lastPublishTime = DateTimeOffset.UtcNow;
                }
                catch
                {
                    _buffer.BufferFix(json);
                    _lastPublishTime = DateTimeOffset.UtcNow;
                }
            }
            else
            {
                _buffer.BufferFix(json);
                _lastPublishTime = DateTimeOffset.UtcNow;
            }
        }
        catch (Exception ex)
        {
            Log.Error("TRACK", $"Error handling fix: {ex.Message}");
        }
    }

    private async Task DrainBufferAsync(CancellationToken ct)
    {
        if (_isDrainingBuffer) return;
        _isDrainingBuffer = true;

        try
        {
            int totalDrained = 0;

            while (!ct.IsCancellationRequested && _mqttConnected)
            {
                var batch = _buffer.GetBufferedFixes(100);
                if (batch.Count == 0) break;

                int published = 0;
                foreach (var payload in batch)
                {
                    if (!_mqttConnected) break;

                    try
                    {
                        await _mqtt.PublishAsync(_config.MqttTopic, payload, ct);
                        published++;
                        Interlocked.Increment(ref _fixesPublished);
                        await Task.Delay(50, ct); // Avoid flooding
                    }
                    catch { break; }
                }

                if (published > 0)
                {
                    _buffer.ClearFixes(published);
                    totalDrained += published;
                }

                if (published < batch.Count) break;
            }

            if (totalDrained > 0)
                Log.Info("TRACK", $"Drained {totalDrained} buffered fixes to MQTT");
        }
        catch (OperationCanceledException) { }
        catch (Exception ex)
        {
            Log.Error("TRACK", $"Error draining buffer: {ex.Message}");
        }
        finally
        {
            _isDrainingBuffer = false;
        }
    }

    private async Task ReconnectAsync(CancellationToken ct)
    {
        try
        {
            await Task.Delay(2000, ct); // Brief pause before reconnect
            if (!_mqttConnected && !ct.IsCancellationRequested)
            {
                await _mqtt.ConnectWithRetryAsync(ct);
            }
        }
        catch (OperationCanceledException) { }
        catch (Exception ex)
        {
            Log.Error("TRACK", $"Reconnect error: {ex.Message}");
        }
    }
}
