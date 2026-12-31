module RsBuild

open System
open System.IO
open System.Threading
open Rocksmith2014.Audio
open Rocksmith2014.DLCProject
open Rocksmith2014.Common
open DLCBuilder

/// Builds one project the way DLC Builder's "Release Build" does; the package lands next to the project file.
/// Returns the package paths; an empty array means the build ended without a package (any result other than
/// `BuildCompleteType.Release`), which the caller (`buildWithStatus`) counts as a failure.
let private buildOne (config: Configuration) (path: string) =
    async {
        let! project = DLCProject.load path |> Async.AwaitTask
        // Same as DLC Builder's automatic volume: BS.1770 loudness against -16 LUFS.
        let project =
            { project with
                AudioFile = { project.AudioFile with Volume = Volume.calculate project.AudioFile.Path }
                AudioPreviewFile = { project.AudioPreviewFile with Volume = Volume.calculate project.AudioPreviewFile.Path } }
        let! result, _ = ReleasePackageBuilder.build (Some path) config project
        match result with
        | BuildCompleteType.Release paths -> return paths
        | _ -> return Array.empty
    }

/// The project files of the arguments: a folder gives every .rs2dlc under it; "@list" reads the paths from the
/// text file "list", one per line (build_dlc.py uses it when the paths would not fit Windows' 32767-character
/// command line); anything else is a project file.
let private projectFiles (args: string array) =
    args
    |> Array.collect (fun a ->
        if a.StartsWith "@" then
            File.ReadAllLines(a.Substring 1) |> Array.map (fun l -> l.Trim()) |> Array.filter (fun l -> l <> "")
        else [| a |])
    |> Array.collect (fun a ->
        if Directory.Exists a then Directory.GetFiles(a, "*.rs2dlc", SearchOption.AllDirectories)
        else [| a |])
    |> Array.sort

/// A song's own folder (e.g. ".../E/007"), found by walking up from a project file's directory to the
/// nearest all-digit folder name. The colour variants of one song (green/red/yellow, one level under it)
/// share generated files in that folder (auto_showlights.xml, the converted .wem audio), so they must not
/// be built at the same time as each other - only builds of DIFFERENT songs may run concurrently.
let rec private songRoot (dir: string) =
    let name = Path.GetFileName(dir: string)
    if name <> "" && name |> Seq.forall Char.IsDigit then dir
    else
        match Path.GetDirectoryName dir with
        | null | "" -> dir
        | parent -> songRoot parent

let private listPackage (path: string) =
    use psarc = Rocksmith2014.PSARC.PSARC.OpenFile path
    for name in psarc.Manifest do
        printfn "%s" name

let private catEntry (path: string) (name: string) =
    use psarc = Rocksmith2014.PSARC.PSARC.OpenFile path
    use ms = new MemoryStream()
    psarc.InflateFile(name, ms).Wait()
    printfn "%s" (Text.Encoding.UTF8.GetString(ms.ToArray()))

/// Runs DLC Builder's arrangement checker on every arrangement of the projects; returns the number of issues.
let private checkProjects (files: string array) =
    let mutable total = 0
    for f in files do
        let project = (DLCProject.load f).Result
        for arr in project.Arrangements do
            for issue in DLCBuilder.Utils.checkArrangement arr do
                total <- total + 1
                let text = (sprintf "%A" issue).Replace("\n", " ").Replace("  ", " ")
                printfn "%s: %s" (Path.GetFileName(Arrangement.getFile arr)) text
    printfn "%d issues in %d projects" total files.Length
    total

/// Logical processors + 50%, same formula as sjjrs.config.default_jobs() on the Python side.
let private defaultJobs () =
    max 1 (int (Math.Round(float (max 1 Environment.ProcessorCount) * 1.5)))

// printfn/eprintfn alone are not atomic across threads - concurrent builds tear each other's lines apart
// (confirmed: "[[1/8] 2/8] ..." instead of two whole lines). Build each status report as one string first,
// print it under a lock.
let private consoleLock = obj ()
let private logLine (s: string) = lock consoleLock (fun () -> printfn "%s" s)
let private logErr (s: string) = lock consoleLock (fun () -> eprintfn "%s" s)

/// One file's build: reports its own status (never raises - a failure is a `false` in the returned array,
/// counted by the caller). `nextIndex` hands out the "[i/total]" position (shared across every group, since
/// several groups build concurrently - plain incrementing from each one separately would repeat numbers).
let private buildWithStatus (config: Configuration) (total: int) (nextIndex: unit -> int) (f: string) =
    async {
        let i = nextIndex ()
        // A package newer than its project means the song is already built - for every requested platform
        // (PC: "_p.psarc", Mac: "_m.psarc").
        let dir = Path.GetDirectoryName f
        let isDone (suffix: string) =
            Directory.GetFiles(dir, "*" + suffix + ".psarc") |> Array.exists (fun p -> File.GetLastWriteTime p > File.GetLastWriteTime f)
        let done_ =
            config.ReleasePlatforms
            |> Set.forall (fun p -> isDone (match p with PC -> "_p" | Mac -> "_m"))
        if done_ then
            logLine (sprintf "[%d/%d] skip (built) %s" (i + 1) total f)
            return true
        else
            logLine (sprintf "[%d/%d] %s" (i + 1) total f)
            try
                let! paths = buildOne config f
                if paths.Length > 0 then
                    logLine (paths |> Array.map (sprintf "   -> %s") |> String.concat "\n")
                    return true
                else
                    logErr (sprintf "   FAILED %s: the build produced no package" f)
                    return false
            with e ->
                logErr (sprintf "   FAILED %s: %s" f e.Message)
                return false
    }

/// Builds one song's project files one after another (they share generated files in the song's folder), and
/// returns their results in order.
let private buildSongSequential (config: Configuration) (total: int) (nextIndex: unit -> int) (group: string array) =
    async {
        let results = Array.zeroCreate group.Length
        for idx in 0 .. group.Length - 1 do
            let! r = buildWithStatus config total nextIndex group[idx]
            results[idx] <- r
        return results
    }

[<EntryPoint>]
let main args =
  if args.Length > 1 && args[0] = "--check" then
    if checkProjects (projectFiles args[1..]) = 0 then 0 else 1
  elif args.Length = 3 && args[0] = "--cat" then
    catEntry args[1] args[2]
    0
  elif args.Length = 2 && args[0] = "--list" then
    listPackage args[1]
    0
  else
    // --jobs N: how many songs build at once (Wwise conversion + packaging); default logical processors + 50%.
    // Lower it (down to 1, i.e. the old fully sequential behaviour) if concurrent builds turn out to be flaky.
    let jobs, args1 =
        if args.Length > 1 && args[0] = "--jobs" then int args[1], args[2..]
        else defaultJobs (), args
    // --platforms pc,mac: which packages to build (default PC only); a name that is neither is a usage error.
    let platformNames, rest =
        if args1.Length > 1 && args1[0] = "--platforms" then
            args1[1].Split(',', StringSplitOptions.RemoveEmptyEntries ||| StringSplitOptions.TrimEntries) |> Array.map (fun s -> s.ToLowerInvariant()), args1[2..]
        else [| "pc" |], args1
    let platforms = platformNames |> Array.choose (function "pc" -> Some PC | "mac" -> Some Mac | _ -> None) |> Set.ofArray
    let files = projectFiles rest
    if files.Length = 0 || platforms.IsEmpty || platforms.Count <> (platformNames |> Array.distinct |> Array.length) then
        eprintfn "usage: RsBuild [--jobs N] [--platforms pc,mac] <project.rs2dlc | folder | @listfile> ..."
        2
    else
        let config =
            { Configuration.Default with
                ReleasePlatforms = platforms
                OpenFolderAfterReleaseBuild = false
                PostReleaseBuildTasks = Array.empty }
        // DLC Builder asks in a dialog whether the arrangement IDs may be regenerated when the phrase levels changed;
        // there is nobody to ask here, and the projects are rewritten for every build anyway.
        use _ = DLCBuilder.IdRegenerationHelper.RequestConfirmation.Subscribe(fun (_, reply) -> reply.Reply true)
        let groups = files |> Array.groupBy (fun f -> songRoot (Path.GetDirectoryName f)) |> Array.map snd
        let mutable counter = -1
        let nextIndex () = Interlocked.Increment(&counter)
        let results =
            groups
            |> Array.map (buildSongSequential config files.Length nextIndex)
            |> fun cs -> Async.Parallel(cs, maxDegreeOfParallelism = max 1 jobs)
            |> Async.RunSynchronously
            |> Array.collect id
        let failed = results |> Array.filter not |> Array.length
        printfn "done, %d failed" failed
        if failed = 0 then 0 else 1
