using System.Net.Sockets;
using System.Text;

namespace PortAgent.Mqtt;

/// <summary>
/// Minimal MQTT 3.1.1 client for telemetry publishing.
/// Supports CONNECT, PUBLISH (QoS 1), PINGREQ, and DISCONNECT.
/// Auto-reconnects with exponential backoff.
/// </summary>
public class MqttPublisher : IDisposable
{
    private readonly string _host;
    private readonly int _port;
    private readonly string _clientId;
    private readonly string _username;
    private readonly string _password;
    private readonly int _keepAliveSec;

    private TcpClient? _tcp;
    private NetworkStream? _stream;
    private ushort _packetId;
    private Timer? _pingTimer;
    private CancellationTokenSource? _readCts;
    private readonly SemaphoreSlim _writeLock = new(1, 1);
    private bool _disposed;

    public bool IsConnected { get; private set; }

    public event Action? OnConnected;
    public event Action? OnDisconnected;

    public MqttPublisher(string host, int port, string clientId,
        string username = "", string password = "", int keepAliveSec = 30)
    {
        _host = host;
        _port = port;
        _clientId = clientId;
        _username = username;
        _password = password;
        _keepAliveSec = keepAliveSec;
    }

    public async Task ConnectAsync(CancellationToken ct)
    {
        try
        {
            Log.Info("MQTT", $"Connecting to {_host}:{_port}...");

            _tcp = new TcpClient();
            await _tcp.ConnectAsync(_host, _port, ct);
            _stream = _tcp.GetStream();
            _stream.ReadTimeout = (_keepAliveSec + 10) * 1000;

            await SendConnectPacketAsync(ct);

            // Read CONNACK: type 0x20, length 2, flags, return code
            byte typeByte = await ReadByteAsync(ct);
            int remainingLen = await ReadRemainingLengthAsync(ct);
            var body = await ReadBytesAsync(remainingLen, ct);

            if ((typeByte >> 4) != 2 || body.Length < 2)
                throw new Exception("Invalid CONNACK");
            if (body[1] != 0)
                throw new Exception($"MQTT connection refused: code {body[1]}");

            IsConnected = true;
            Log.Info("MQTT", $"Connected to {_host}:{_port}");

            // Start keepalive
            _pingTimer = new Timer(_ => _ = SendPingAsync(), null,
                TimeSpan.FromSeconds(_keepAliveSec),
                TimeSpan.FromSeconds(_keepAliveSec));

            // Background reader for PUBACK/PINGRESP
            _readCts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            _ = ReadLoopAsync(_readCts.Token);

            OnConnected?.Invoke();
        }
        catch (Exception ex) when (ex is not OperationCanceledException)
        {
            Log.Error("MQTT", $"Connection failed: {ex.Message}");
            Cleanup();
            throw;
        }
    }

    public async Task ConnectWithRetryAsync(CancellationToken ct)
    {
        var delay = TimeSpan.FromSeconds(1);
        var maxDelay = TimeSpan.FromSeconds(60);

        while (!ct.IsCancellationRequested)
        {
            try
            {
                await ConnectAsync(ct);
                return;
            }
            catch (OperationCanceledException) { return; }
            catch
            {
                Log.Info("MQTT", $"Retrying in {delay.TotalSeconds:F0}s...");
                await Task.Delay(delay, ct);
                delay = TimeSpan.FromSeconds(Math.Min(delay.TotalSeconds * 2, maxDelay.TotalSeconds));
            }
        }
    }

    public async Task PublishAsync(string topic, string payload, CancellationToken ct = default)
    {
        if (!IsConnected || _stream == null)
            throw new InvalidOperationException("Not connected");

        var topicBytes = Encoding.UTF8.GetBytes(topic);
        var payloadBytes = Encoding.UTF8.GetBytes(payload);

        _packetId++;
        if (_packetId == 0) _packetId = 1;

        // PUBLISH: type 3, QoS 1 → fixed header byte = 0x32
        int remainingLength = 2 + topicBytes.Length + 2 + payloadBytes.Length;

        using var ms = new MemoryStream();
        ms.WriteByte(0x32);
        WriteRemainingLength(ms, remainingLength);
        WriteUInt16(ms, (ushort)topicBytes.Length);
        ms.Write(topicBytes);
        WriteUInt16(ms, _packetId);
        ms.Write(payloadBytes);

        await WriteBytesAsync(ms.ToArray(), ct);
    }

    public async Task DisconnectAsync()
    {
        if (_stream != null && IsConnected)
        {
            try { await WriteBytesAsync([0xE0, 0x00], default); }
            catch { /* best effort */ }
        }
        Cleanup();
    }

    #region Protocol helpers

    private async Task SendConnectPacketAsync(CancellationToken ct)
    {
        var clientIdBytes = Encoding.UTF8.GetBytes(_clientId);
        var usernameBytes = !string.IsNullOrEmpty(_username) ? Encoding.UTF8.GetBytes(_username) : null;
        var passwordBytes = !string.IsNullOrEmpty(_password) ? Encoding.UTF8.GetBytes(_password) : null;

        byte connectFlags = 0x02; // Clean session
        if (usernameBytes != null) connectFlags |= 0x80;
        if (passwordBytes != null) connectFlags |= 0x40;

        int remainingLength = 10 + 2 + clientIdBytes.Length;
        if (usernameBytes != null) remainingLength += 2 + usernameBytes.Length;
        if (passwordBytes != null) remainingLength += 2 + passwordBytes.Length;

        using var ms = new MemoryStream();
        ms.WriteByte(0x10); // CONNECT
        WriteRemainingLength(ms, remainingLength);

        // Protocol name "MQTT"
        WriteUInt16(ms, 4);
        ms.Write(Encoding.UTF8.GetBytes("MQTT"));
        ms.WriteByte(0x04);       // Protocol level 4 (3.1.1)
        ms.WriteByte(connectFlags);
        WriteUInt16(ms, (ushort)_keepAliveSec);

        // Payload: client ID
        WriteUInt16(ms, (ushort)clientIdBytes.Length);
        ms.Write(clientIdBytes);

        if (usernameBytes != null)
        {
            WriteUInt16(ms, (ushort)usernameBytes.Length);
            ms.Write(usernameBytes);
        }
        if (passwordBytes != null)
        {
            WriteUInt16(ms, (ushort)passwordBytes.Length);
            ms.Write(passwordBytes);
        }

        await WriteBytesAsync(ms.ToArray(), ct);
    }

    private async Task SendPingAsync()
    {
        if (!IsConnected || _stream == null) return;
        try { await WriteBytesAsync([0xC0, 0x00], default); }
        catch { HandleDisconnect(); }
    }

    private async Task ReadLoopAsync(CancellationToken ct)
    {
        try
        {
            while (!ct.IsCancellationRequested && IsConnected && _stream != null)
            {
                byte typeByte = await ReadByteAsync(ct);
                int len = await ReadRemainingLengthAsync(ct);
                if (len > 0)
                    await ReadBytesAsync(len, ct); // Consume PUBACK/PINGRESP body
            }
        }
        catch (OperationCanceledException) { }
        catch { HandleDisconnect(); }
    }

    #endregion

    #region IO helpers

    private async Task WriteBytesAsync(byte[] data, CancellationToken ct)
    {
        await _writeLock.WaitAsync(ct);
        try
        {
            await _stream!.WriteAsync(data, ct);
            await _stream.FlushAsync(ct);
        }
        finally { _writeLock.Release(); }
    }

    private async Task<byte> ReadByteAsync(CancellationToken ct)
    {
        var buf = new byte[1];
        int read = await _stream!.ReadAsync(buf, 0, 1, ct);
        if (read == 0) throw new EndOfStreamException();
        return buf[0];
    }

    private async Task<int> ReadRemainingLengthAsync(CancellationToken ct)
    {
        int value = 0, multiplier = 1;
        byte encoded;
        do
        {
            encoded = await ReadByteAsync(ct);
            value += (encoded & 0x7F) * multiplier;
            multiplier *= 128;
        } while ((encoded & 0x80) != 0);
        return value;
    }

    private async Task<byte[]> ReadBytesAsync(int count, CancellationToken ct)
    {
        var buf = new byte[count];
        int offset = 0;
        while (offset < count)
        {
            int read = await _stream!.ReadAsync(buf, offset, count - offset, ct);
            if (read == 0) throw new EndOfStreamException();
            offset += read;
        }
        return buf;
    }

    private static void WriteRemainingLength(MemoryStream ms, int length)
    {
        do
        {
            byte b = (byte)(length % 128);
            length /= 128;
            if (length > 0) b |= 0x80;
            ms.WriteByte(b);
        } while (length > 0);
    }

    private static void WriteUInt16(MemoryStream ms, ushort value)
    {
        ms.WriteByte((byte)(value >> 8));
        ms.WriteByte((byte)(value & 0xFF));
    }

    #endregion

    private void HandleDisconnect()
    {
        if (!IsConnected) return;
        IsConnected = false;
        Log.Warn("MQTT", "Connection lost");
        Cleanup();
        OnDisconnected?.Invoke();
    }

    private void Cleanup()
    {
        IsConnected = false;
        _pingTimer?.Dispose();
        _pingTimer = null;
        _readCts?.Cancel();
        _readCts?.Dispose();
        _readCts = null;
        try { _stream?.Dispose(); } catch { }
        _stream = null;
        try { _tcp?.Dispose(); } catch { }
        _tcp = null;
    }

    public void Dispose()
    {
        if (_disposed) return;
        _disposed = true;
        Cleanup();
        _writeLock.Dispose();
    }
}
