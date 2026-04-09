using PortAgent.Models;

namespace PortAgent.Gps;

/// <summary>
/// Real GPS provider using Windows Location API (Windows.Devices.Geolocation).
/// Requires Windows 10+ with location services enabled.
/// For Zebra rugged devices (VC80x, VC83) with built-in GPS.
/// </summary>
public class WindowsGpsProvider : IGpsProvider
{
    public event Action<GpsFix>? OnFixReceived;

    public Task StartAsync(CancellationToken cancellationToken)
    {
        Log.Info("GPS", "Starting Windows GPS provider (1 Hz polling)");

        try
        {
            var geolocator = new Windows.Devices.Geolocation.Geolocator
            {
                DesiredAccuracyInMeters = 1,
                ReportInterval = 1000
            };

            geolocator.PositionChanged += (sender, args) =>
            {
                var pos = args.Position.Coordinate;
                var fix = new GpsFix(
                    Latitude: pos.Point.Position.Latitude,
                    Longitude: pos.Point.Position.Longitude,
                    Heading: (float)(pos.Heading ?? 0.0),
                    SpeedKmh: (float)((pos.Speed ?? 0.0) * 3.6),
                    Hdop: (float)(pos.Accuracy / 5.0),
                    Timestamp: pos.Timestamp
                );

                OnFixReceived?.Invoke(fix);
            };

            geolocator.StatusChanged += (sender, args) =>
            {
                Log.Info("GPS", $"Status changed: {args.Status}");
            };

            Log.Info("GPS", "Windows GPS provider started");
        }
        catch (Exception ex)
        {
            Log.Error("GPS", $"Failed to initialize Windows GPS: {ex.Message}");
            throw;
        }

        return Task.CompletedTask;
    }

    public Task StopAsync()
    {
        Log.Info("GPS", "Stopping Windows GPS provider");
        return Task.CompletedTask;
    }
}
