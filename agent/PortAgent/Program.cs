using PortAgent;
using PortAgent.Buffer;
using PortAgent.Config;
using PortAgent.Gps;
using PortAgent.Mqtt;
using PortAgent.Services;

// ──────────────────────────────────────────────────────────────
// Port Agent — ITV/RTG Telemetry Agent for Zebra Windows Devices
// ──────────────────────────────────────────────────────────────

Log.Info("AGENT", "Port Agent starting...");

// Load configuration
var configPath = Path.Combine(AppContext.BaseDirectory, "appsettings.json");
if (!File.Exists(configPath))
{
    Log.Error("AGENT", $"Config file not found: {configPath}");
    return 1;
}
var config = AgentConfig.Load(configPath);

Log.Info("AGENT", $"Vehicle: {config.VehicleId} ({config.VehicleType})");
Log.Info("AGENT", $"MQTT: {config.MqttHost}:{config.MqttPort}");
Log.Info("AGENT", $"GPS: {config.GpsProvider}");

// Graceful shutdown via Ctrl+C
using var cts = new CancellationTokenSource();
Console.CancelKeyPress += (_, e) =>
{
    e.Cancel = true;
    Log.Info("AGENT", "Shutdown requested (Ctrl+C)");
    cts.Cancel();
};

// Create components
IGpsProvider gps = config.GpsProvider.ToLowerInvariant() switch
{
    "windows" => new WindowsGpsProvider(),
    _ => new SimulatedGpsProvider()
};

var mqtt = new MqttPublisher(
    config.MqttHost,
    config.MqttPort,
    $"port-agent-{config.VehicleId}",
    config.MqttUsername,
    config.MqttPassword);

var buffer = new OfflineBuffer();

var service = new TrackingService(config, gps, mqtt, buffer);

// Run until cancelled
try
{
    await service.RunAsync(cts.Token);
}
catch (OperationCanceledException) { }
finally
{
    mqtt.Dispose();
    Log.Info("AGENT", "Port Agent stopped.");
}

return 0;
