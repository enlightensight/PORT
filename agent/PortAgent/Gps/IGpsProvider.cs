using PortAgent.Models;

namespace PortAgent.Gps;

public interface IGpsProvider
{
    event Action<GpsFix>? OnFixReceived;
    Task StartAsync(CancellationToken cancellationToken);
    Task StopAsync();
}
