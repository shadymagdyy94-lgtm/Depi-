using Microsoft.AnalysisServices.AdomdClient;

// Phase 9: check the model inside a running Power BI Desktop (its local engine; port in
// %USERPROFILE%\Microsoft\Power BI Desktop Store App\AnalysisServicesWorkspaces\*\Data\msmdsrv.port.txt).
//   dotnet run --project powerbi\tools\dax_check -- <port> --refresh          Refresh (same as the Desktop button)
//   dotnet run --project powerbi\tools\dax_check -- <port> <file.dax> [role]  run the queries (separated by "----"),
//                                                                             optionally as an RLS role
// Verified 2026-12-03: counts.dax / measures.dax = Gold; rls.dax as "Segment Mass" -> 61,851 customers only.
var port = args[0];
if (args[1] == "--refresh")
{
    var srv = new Microsoft.AnalysisServices.Tabular.Server();
    srv.Connect($"Data Source=localhost:{port}");
    var model = srv.Databases[0].Model;
    var t0 = DateTime.Now;
    model.RequestRefresh(Microsoft.AnalysisServices.Tabular.RefreshType.Full);
    var res = model.SaveChanges();
    Console.WriteLine($"refresh done in {(DateTime.Now - t0).TotalSeconds:F0}s, messages={res.XmlaResults?.Count ?? 0}");
    if (res.XmlaResults != null)
        foreach (var x in res.XmlaResults) Console.WriteLine(x.ToString());
    srv.Disconnect();
    return;
}
var queries = File.ReadAllText(args[1]).Split("\n----", StringSplitOptions.RemoveEmptyEntries);
var cs = $"Data Source=localhost:{port}" + (args.Length > 2 ? $";Roles={args[2]}" : "");
using var con = new AdomdConnection(cs);
con.Open();
Console.WriteLine($"db={con.Database}");
foreach (var q in queries)
{
    if (string.IsNullOrWhiteSpace(q)) continue;
    try
    {
        using var cmd = new AdomdCommand(q.Trim(), con);
        using var r = cmd.ExecuteReader();
        var names = Enumerable.Range(0, r.FieldCount).Select(r.GetName).ToArray();
        while (r.Read())
            Console.WriteLine(string.Join(" | ", names.Select((n, i) => $"{n.Split('[').Last().TrimEnd(']')}={r.GetValue(i)}")));
    }
    catch (Exception e) { Console.WriteLine("ERR " + e.Message.Split('\n')[0]); }
}
