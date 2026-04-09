namespace PortAgent.Models;

public record GpsFix(
    double Latitude,
    double Longitude,
    float Heading,
    float SpeedKmh,
    float Hdop,
    DateTimeOffset Timestamp
);
