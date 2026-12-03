using Microsoft.AnalysisServices.Tabular;

// Phase 9: parse a TMDL folder with Microsoft's serializer (TOM, the library Power BI tools use) and print a summary;
// exit 1 on any syntax / reference error.  dotnet run --project powerbi\tools\tmdl_check -- powerbi\FinTech360.SemanticModel\definition
var folder = args[0];
try
{
    var db = TmdlSerializer.DeserializeDatabaseFromFolder(folder);
    var m = db.Model;
    Console.WriteLine($"OK compat={db.CompatibilityLevel} tables={m.Tables.Count} rels={m.Relationships.Count} roles={m.Roles.Count} expr={m.Expressions.Count}");
    foreach (var t in m.Tables)
    {
        var mode = t.Partitions.Count > 0 ? t.Partitions[0].Mode.ToString() : "-";
        Console.WriteLine($"  {t.Name}: cols={t.Columns.Count} measures={t.Measures.Count} partitions={t.Partitions.Count} mode={mode} cat={t.DataCategory}");
    }
    foreach (SingleColumnRelationship r in m.Relationships)
        Console.WriteLine($"  rel {r.FromTable.Name}.{r.FromColumn.Name} ({r.FromCardinality}) -> {r.ToTable.Name}.{r.ToColumn.Name} ({r.ToCardinality}) {r.CrossFilteringBehavior} active={r.IsActive}");
    foreach (var role in m.Roles)
        foreach (var tp in role.TablePermissions)
            Console.WriteLine($"  role {role.Name}: {tp.Table.Name} := {tp.FilterExpression}");
    var key = m.Tables["Date"].Columns["full_date"];
    Console.WriteLine($"  Date key full_date isKey={key.IsKey}");
}
catch (Exception e)
{
    Console.WriteLine("FAIL " + e.GetType().Name + ": " + e.Message);
    Environment.Exit(1);
}
