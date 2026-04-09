using System.Text.Json;
using System.Text.Json.Serialization;

namespace PortAgent.Models;

public class TelemetryMessage
{
    [JsonPropertyName("vid")]
    public string VehicleId { get; set; } = "";

    [JsonPropertyName("ts")]
    public long Timestamp { get; set; }

    [JsonPropertyName("lat")]
    public double Latitude { get; set; }

    [JsonPropertyName("lng")]
    public double Longitude { get; set; }

    [JsonPropertyName("hdg")]
    public float Heading { get; set; }

    [JsonPropertyName("spd")]
    public float Speed { get; set; }

    [JsonPropertyName("acc")]
    public float Accuracy { get; set; }

    private static readonly JsonSerializerOptions SerializerOptions = new()
    {
        DefaultIgnoreCondition = JsonIgnoreCondition.Never,
        WriteIndented = false
    };

    public string ToJson() => JsonSerializer.Serialize(this, SerializerOptions);

    public static TelemetryMessage? FromJson(string json) =>
        JsonSerializer.Deserialize<TelemetryMessage>(json, SerializerOptions);
}
