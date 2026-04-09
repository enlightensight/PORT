namespace PortAgent;

/// <summary>
/// Simple console logger with timestamps and component tags.
/// </summary>
public static class Log
{
    private static readonly object Lock = new();

    public static void Info(string tag, string message)
    {
        Write("INF", tag, message, ConsoleColor.Green);
    }

    public static void Warn(string tag, string message)
    {
        Write("WRN", tag, message, ConsoleColor.Yellow);
    }

    public static void Error(string tag, string message)
    {
        Write("ERR", tag, message, ConsoleColor.Red);
    }

    private static void Write(string level, string tag, string message, ConsoleColor color)
    {
        lock (Lock)
        {
            var ts = DateTime.Now.ToString("HH:mm:ss.fff");
            var prev = Console.ForegroundColor;
            Console.ForegroundColor = color;
            Console.WriteLine($"[{ts}] [{level}] [{tag}] {message}");
            Console.ForegroundColor = prev;
        }
    }
}
