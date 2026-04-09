using PortAgent.Models;

namespace PortAgent.Gps;

/// <summary>
/// Simulated GPS provider for development and testing.
/// Generates a random walk around the JNPT port area at 1 Hz.
/// </summary>
public class SimulatedGpsProvider : IGpsProvider
{
    private Timer? _timer;
    private readonly Random _rng = new();

    // JNPT port center coordinates (on verified road network)
    private double _lat = 18.9555;
    private double _lng = 72.9525;
    private float _heading = 0f;
    private float _speed = 15f;

    public event Action<GpsFix>? OnFixReceived;

    public Task StartAsync(CancellationToken cancellationToken)
    {
        Log.Info("GPS", "Starting simulated GPS provider (1 Hz, JNPT area)");
        _timer = new Timer(GenerateFix, null, 0, 1000);
        return Task.CompletedTask;
    }

    public Task StopAsync()
    {
        Log.Info("GPS", "Stopping simulated GPS provider");
        _timer?.Dispose();
        _timer = null;
        return Task.CompletedTask;
    }

    private void GenerateFix(object? state)
    {
        // Smooth heading changes
        _heading += (_rng.NextSingle() - 0.5f) * 30f;
        _heading = ((_heading % 360f) + 360f) % 360f;

        // Vary speed: mostly moving, occasionally idle
        _speed += (_rng.NextSingle() - 0.5f) * 4f;
        _speed = Math.Clamp(_speed, 0f, 35f);

        // Occasionally go idle or resume
        if (_rng.NextDouble() < 0.02) _speed = 0f;
        if (_rng.NextDouble() < 0.05 && _speed == 0f) _speed = 10f + _rng.NextSingle() * 10f;

        // Move position based on heading and speed
        double headingRad = _heading * Math.PI / 180.0;
        double distKm = _speed / 3600.0; // distance in km for 1 second
        double dLat = distKm / 111.32 * Math.Cos(headingRad);
        double dLng = distKm / (111.32 * Math.Cos(_lat * Math.PI / 180.0)) * Math.Sin(headingRad);

        _lat += dLat;
        _lng += dLng;

        // Keep within JNPT port area (~500m radius from center, on land)
        double distFromCenter = Math.Sqrt(
            Math.Pow((_lat - 18.9555) * 111320, 2) +
            Math.Pow((_lng - 72.9525) * 111320 * Math.Cos(18.9555 * Math.PI / 180.0), 2));

        if (distFromCenter > 500)
        {
            _heading = (float)(Math.Atan2(72.9525 - _lng, 18.9555 - _lat) * 180.0 / Math.PI);
            _heading = ((_heading % 360f) + 360f) % 360f;
        }

        var fix = new GpsFix(
            Latitude: Math.Round(_lat, 7),
            Longitude: Math.Round(_lng, 7),
            Heading: MathF.Round(_heading, 1),
            SpeedKmh: MathF.Round(_speed, 1),
            Hdop: 0.8f + _rng.NextSingle() * 1.5f,
            Timestamp: DateTimeOffset.UtcNow
        );

        OnFixReceived?.Invoke(fix);
    }
}
