namespace PortAgent.Buffer;

/// <summary>
/// File-based offline buffer for GPS telemetry when MQTT is unavailable.
/// Stores JSON payloads as lines in a .jsonl file.
/// Thread-safe via locking.
/// </summary>
public class OfflineBuffer
{
    private readonly string _filePath;
    private readonly object _lock = new();

    public OfflineBuffer(string? dataDir = null)
    {
        var dir = dataDir ?? Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "PortAgent");
        Directory.CreateDirectory(dir);
        _filePath = Path.Combine(dir, "buffer.jsonl");
        Log.Info("BUFFER", $"Offline buffer at {_filePath}");
    }

    public void BufferFix(string jsonPayload)
    {
        lock (_lock)
        {
            File.AppendAllText(_filePath, jsonPayload + "\n");
        }
    }

    public List<string> GetBufferedFixes(int limit = 500)
    {
        lock (_lock)
        {
            if (!File.Exists(_filePath)) return [];

            var lines = File.ReadAllLines(_filePath)
                .Where(l => !string.IsNullOrWhiteSpace(l))
                .Take(limit)
                .ToList();
            return lines;
        }
    }

    public void ClearFixes(int count)
    {
        lock (_lock)
        {
            if (!File.Exists(_filePath)) return;

            var allLines = File.ReadAllLines(_filePath)
                .Where(l => !string.IsNullOrWhiteSpace(l))
                .ToArray();

            if (count >= allLines.Length)
            {
                File.Delete(_filePath);
            }
            else
            {
                var remaining = allLines.Skip(count);
                File.WriteAllLines(_filePath, remaining);
            }
        }
    }

    public int GetBufferedCount()
    {
        lock (_lock)
        {
            if (!File.Exists(_filePath)) return 0;
            return File.ReadAllLines(_filePath).Count(l => !string.IsNullOrWhiteSpace(l));
        }
    }

    public void CleanupOldFixes(TimeSpan maxAge)
    {
        lock (_lock)
        {
            if (!File.Exists(_filePath)) return;

            var cutoff = DateTimeOffset.UtcNow.Subtract(maxAge).ToUnixTimeMilliseconds();
            var lines = File.ReadAllLines(_filePath)
                .Where(l => !string.IsNullOrWhiteSpace(l))
                .ToArray();

            // Parse timestamp from each JSON line and keep only recent ones
            var kept = new List<string>();
            foreach (var line in lines)
            {
                try
                {
                    // Quick parse: find "ts": value in the JSON
                    var tsIdx = line.IndexOf("\"ts\":", StringComparison.Ordinal);
                    if (tsIdx >= 0)
                    {
                        var start = tsIdx + 5;
                        var end = line.IndexOfAny([',', '}'], start);
                        if (end > start && long.TryParse(line[start..end], out var ts) && ts >= cutoff)
                        {
                            kept.Add(line);
                            continue;
                        }
                    }
                    // If can't parse, keep the line (safer)
                    kept.Add(line);
                }
                catch
                {
                    kept.Add(line);
                }
            }

            int removed = lines.Length - kept.Count;
            if (removed > 0)
            {
                if (kept.Count == 0)
                    File.Delete(_filePath);
                else
                    File.WriteAllLines(_filePath, kept);
                Log.Info("BUFFER", $"Cleaned up {removed} old buffered fixes");
            }
        }
    }
}
