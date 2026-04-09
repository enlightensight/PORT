using System.Text.Json;
using System.Text.Json.Serialization;

namespace PortAgent.Config;

public class AgentConfig
{
    [JsonPropertyName("VehicleId")]
    public string VehicleId { get; set; } = "ITV-001";

    [JsonPropertyName("VehicleType")]
    public string VehicleType { get; set; } = "itv";

    [JsonPropertyName("MqttHost")]
    public string MqttHost { get; set; } = "localhost";

    [JsonPropertyName("MqttPort")]
    public int MqttPort { get; set; } = 1883;

    [JsonPropertyName("MqttUseTls")]
    public bool MqttUseTls { get; set; } = false;

    [JsonPropertyName("MqttUsername")]
    public string MqttUsername { get; set; } = "";

    [JsonPropertyName("MqttPassword")]
    public string MqttPassword { get; set; } = "";

    [JsonPropertyName("GpsProvider")]
    public string GpsProvider { get; set; } = "simulated";

    [JsonPropertyName("HdopThreshold")]
    public double HdopThreshold { get; set; } = 5.0;

    [JsonPropertyName("MovingSpeedThreshold")]
    public double MovingSpeedThreshold { get; set; } = 2.0;

    [JsonPropertyName("MovingPublishIntervalMs")]
    public int MovingPublishIntervalMs { get; set; } = 2000;

    [JsonPropertyName("IdlePublishIntervalMs")]
    public int IdlePublishIntervalMs { get; set; } = 10000;

    public string MqttTopic => $"port/jnpt/{VehicleType}/{VehicleId}/telemetry";

    public static AgentConfig Load(string path)
    {
        var json = File.ReadAllText(path);
        using var doc = JsonDocument.Parse(json);
        var agentSection = doc.RootElement.GetProperty("Agent");
        return JsonSerializer.Deserialize<AgentConfig>(agentSection.GetRawText())
               ?? new AgentConfig();
    }
}
