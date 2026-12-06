using ACadSharp;
using ACadSharp.Entities;
using ACadSharp.IO;
using System.Security.Cryptography;
using System.Text.Json;

const string Version = "pdf-lab-cad-bridge-2 ACadSharp/3.8.67";
if (args is ["--version"]) { Console.WriteLine(Version); return 0; }
if (args.Length != 3 || args[0] != "convert") {
    Console.Error.WriteLine("Usage: CadTextBridge convert input.dwg output-directory");
    return 2;
}
string phase = "read";
var notifications = new List<object>();
NotificationEventHandler onNote = (_, e) => {
    if (notifications.Count >= 10000) throw new InvalidDataException("Diagnostic budget exceeded");
    notifications.Add(new { phase, type = e.NotificationType.ToString(),
        message = e.Message.Length <= 2048 ? e.Message : e.Message[..2048],
        message_truncated = e.Message.Length > 2048, exception = e.Exception?.GetType().FullName });
};
try {
    string input = Path.GetFullPath(args[1]), folder = Path.GetFullPath(args[2]);
    var info = new FileInfo(input);
    if (!info.Exists || info.Length <= 0 || info.Length > 100 * 1024 * 1024)
        throw new InvalidDataException("Nonempty CAD input up to 100 MiB required");
    Directory.CreateDirectory(folder);
    var config = new DwgReaderConfiguration {
        Failsafe = false, KeepUnknownEntities = true, KeepUnknownNonGraphicalObjects = true
    };
    var document = DwgReader.Read(input, config, onNote);
    var entities = new List<Entity>();
    var seen = new HashSet<ulong>();
    void Add(Entity entity) {
        if (!seen.Add(entity.Handle)) return;
        if (entities.Count >= 200000) throw new InvalidDataException("Entity inventory budget exceeded");
        entities.Add(entity);
        if (entity is Insert insert) foreach (var attribute in insert.Attributes) Add(attribute);
    }
    foreach (var block in document.BlockRecords) foreach (var entity in block.Entities) Add(entity);
    var context = entities.Where(e => e is TextEntity or MText or Line or Insert or Viewport)
        .Select(e => new { handle = e.Handle.ToString("X"), attributes = NativeContext.Capture(e),
            frozen_layers = (e as Viewport)?.FrozenLayers.Select(l => l.Name).ToArray() }).ToArray();
    var layers = document.Layers.Select(layer => new { name = layer.Name, is_on = layer.IsOn,
        is_frozen = ((int)layer.Flags & 1) != 0, plot = layer.PlotFlag }).ToArray();
    var layouts = document.Layouts.Select(layout => new { name = layout.Name,
        block_handle = layout.AssociatedBlock.Handle.ToString("X") }).ToArray();
    var text = new List<object>();
    long characters = 0;
    foreach (var entity in entities) {
        string? value = entity switch {
            AttributeBase attribute when attribute.MText != null => attribute.MText.Value,
            MText multi => multi.Value,
            TextEntity single => single.Value,
            _ => null
        };
        if (value == null) continue;
        characters += value.Length;
        if (characters > 10000000 || text.Count >= 20000)
            throw new InvalidDataException("Native text inventory budget exceeded");
        text.Add(new { handle = entity.Handle.ToString("X"), kind = entity.ObjectName,
            owner_handle = entity.Owner?.Handle.ToString("X"), raw_text = value,
            attribute_tag = (entity as AttributeBase)?.Tag });
    }
    string destination = Path.Combine(folder, "converted.dxf");
    phase = "write";
    using (var output = new LimitedWriteStream(File.Create(destination), 256L * 1024 * 1024))
        DxfWriter.Write(output, document, notification: onNote);
    var evidence = new {
        schema_version = "cad-reader-2", bridge_version = Version,
        bridge_assembly_sha256 = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(
            System.Reflection.Assembly.GetExecutingAssembly().Location))).ToLowerInvariant(),
        reader_assembly_sha256 = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(
            typeof(DwgReader).Assembly.Location))).ToLowerInvariant(),
        runtime = System.Runtime.InteropServices.RuntimeInformation.FrameworkDescription,
        source_sha256 = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(input))).ToLowerInvariant(),
        dxf_sha256 = Convert.ToHexString(SHA256.HashData(File.ReadAllBytes(destination))).ToLowerInvariant(),
        native_text = text,
        native_context = context, native_layers = layers, native_layouts = layouts,
        entity_counts = entities.GroupBy(e => e.ObjectName).ToDictionary(g => g.Key, g => g.Count()),
        unknown_graphical_entities = entities.OfType<UnknownEntity>().Select(e => e.Handle.ToString("X")).ToArray(),
        notifications
    };
    byte[] evidenceBytes = JsonSerializer.SerializeToUtf8Bytes(evidence,
        new JsonSerializerOptions { WriteIndented = true });
    if (evidenceBytes.Length > 64 * 1024 * 1024) throw new InvalidDataException("Evidence size budget exceeded");
    File.WriteAllBytes(Path.Combine(folder, "reader_evidence.json"), evidenceBytes);
    Console.WriteLine(Version);
    return 0;
} catch (Exception error) {
    Console.Error.WriteLine($"{error.GetType().Name}: {error.Message[..Math.Min(2048, error.Message.Length)]}");
    return 1;
}

sealed class LimitedWriteStream(Stream inner, long limit) : Stream {
    public override bool CanRead => false;
    public override bool CanSeek => inner.CanSeek;
    public override bool CanWrite => true;
    public override long Length => inner.Length;
    public override long Position { get => inner.Position; set {
        Check(value); inner.Position = value;
    } }
    private void Check(long end) {
        if (end < 0 || end > limit) throw new IOException("DXF output size budget exceeded");
    }
    public override void Write(byte[] buffer, int offset, int count) {
        Check(checked(Position + count)); inner.Write(buffer, offset, count);
    }
    public override void Write(ReadOnlySpan<byte> buffer) {
        Check(checked(Position + buffer.Length)); inner.Write(buffer);
    }
    public override long Seek(long offset, SeekOrigin origin) {
        long position = origin switch {
            SeekOrigin.Begin => offset,
            SeekOrigin.Current => checked(Position + offset),
            SeekOrigin.End => checked(Length + offset),
            _ => throw new ArgumentOutOfRangeException(nameof(origin))
        };
        Position = position; return position;
    }
    public override void SetLength(long value) { Check(value); inner.SetLength(value); }
    public override void Flush() => inner.Flush();
    public override int Read(byte[] buffer, int offset, int count) => throw new NotSupportedException();
    protected override void Dispose(bool disposing) {
        if (disposing) inner.Dispose(); base.Dispose(disposing);
    }
}
