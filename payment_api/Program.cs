using System.Collections.Concurrent;
using System.Threading.Channels;

var builder = WebApplication.CreateBuilder(args);
builder.Services.AddSingleton(Channel.CreateUnbounded<OomCommand>());
builder.Services.AddSingleton<FaultStatusStore>();
builder.Services.AddHostedService<OomWorker>();
builder.Services.AddHealthChecks();

var app = builder.Build();
app.MapHealthChecks("/healthz");
app.MapGet("/", () => Results.Ok(new { service = "payment-api", status = "ready" }));
app.MapGet("/api/payments/{id}", (string id) => Results.Ok(new
{
    id,
    status = "settled",
    amount = 1280,
    currency = "TWD"
}));

app.MapGet("/api/faults/{incidentId}", (string incidentId, FaultStatusStore store) =>
    store.TryGet(incidentId, out var state) ? Results.Ok(state) : Results.NotFound());

app.MapPost("/api/faults/oom", async (
    OomRequest request,
    Channel<OomCommand> queue,
    FaultStatusStore store,
    IConfiguration configuration) =>
{
    if (!configuration.GetValue("FAULT_INJECTION_ENABLED", false))
    {
        return Results.Problem(
            "Fault injection is disabled. Set FAULT_INJECTION_ENABLED=true only in an isolated lab.",
            statusCode: StatusCodes.Status403Forbidden);
    }

    if (string.IsNullOrWhiteSpace(request.IncidentId) || request.ChunkMb is < 1 or > 64 || request.IntervalMs is < 20 or > 5000)
    {
        return Results.ValidationProblem(new Dictionary<string, string[]>
        {
            ["request"] = ["incidentId is required; chunkMb must be 1-64 and intervalMs 20-5000."]
        });
    }

    var command = new OomCommand(request.IncidentId, request.ChunkMb, request.IntervalMs);
    store.Set(request.IncidentId, new FaultState(request.IncidentId, "queued", 0, DateTimeOffset.UtcNow));
    await queue.Writer.WriteAsync(command);
    return Results.Accepted($"/api/faults/{request.IncidentId}", new
    {
        request.IncidentId,
        status = "queued",
        message = "OOM allocation will start in the background. The pod is expected to be restarted by Kubernetes."
    });
});

app.Run();

public sealed record OomRequest(string IncidentId, int ChunkMb = 8, int IntervalMs = 150);
public sealed record OomCommand(string IncidentId, int ChunkMb, int IntervalMs);
public sealed record FaultState(string IncidentId, string Status, long AllocatedMb, DateTimeOffset UpdatedAt);

public sealed class FaultStatusStore
{
    private readonly ConcurrentDictionary<string, FaultState> _states = new();
    public void Set(string id, FaultState state) => _states[id] = state;
    public bool TryGet(string id, out FaultState? state) => _states.TryGetValue(id, out state);
}

public sealed class OomWorker(
    Channel<OomCommand> queue,
    FaultStatusStore store,
    IConfiguration configuration,
    ILogger<OomWorker> logger) : BackgroundService
{
    private readonly List<byte[]> _retained = [];

    protected override async Task ExecuteAsync(CancellationToken stoppingToken)
    {
        await foreach (var command in queue.Reader.ReadAllAsync(stoppingToken))
        {
            logger.LogWarning("Starting OOM incident {IncidentId}, chunk={ChunkMb}MiB interval={IntervalMs}ms",
                command.IncidentId, command.ChunkMb, command.IntervalMs);
            var maxAllocationMb = configuration.GetValue("MAX_ALLOCATION_MB", 2048);
            long allocatedMb = 0;
            try
            {
                while (!stoppingToken.IsCancellationRequested && allocatedMb < maxAllocationMb)
                {
                    var block = GC.AllocateUninitializedArray<byte>(command.ChunkMb * 1024 * 1024, pinned: true);
                    block[0] = 1;
                    block[^1] = 1;
                    _retained.Add(block);
                    allocatedMb += command.ChunkMb;
                    store.Set(command.IncidentId, new FaultState(command.IncidentId, "allocating", allocatedMb, DateTimeOffset.UtcNow));
                    logger.LogWarning("OOM incident {IncidentId}: retained {AllocatedMb}MiB", command.IncidentId, allocatedMb);
                    await Task.Delay(command.IntervalMs, stoppingToken);
                }
                store.Set(command.IncidentId, new FaultState(command.IncidentId, "limit-reached", allocatedMb, DateTimeOffset.UtcNow));
            }
            catch (OperationCanceledException) when (stoppingToken.IsCancellationRequested) { }
            catch (OutOfMemoryException)
            {
                logger.LogCritical("Managed OutOfMemoryException for incident {IncidentId} after {AllocatedMb}MiB", command.IncidentId, allocatedMb);
                Environment.FailFast($"Injected OOM incident {command.IncidentId}");
            }
        }
    }
}
