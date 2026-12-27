// Injected logger for the 1.0 build. Compiled against the game's own
// mscorlib/UnityEngine (net 2.0 profile) and called from patched IL:
//   Contraption::Update            -> PigProbe.Tick(object)
//   Contraption::StartContraption  -> PigProbe.Start(object)
//   Contraption::StopContraption   -> PigProbe.Stop(object)
// Writes one file next to BadPiggies.exe. Rovio's types are touched by name
// only through reflection except the always-present UnityEngine ones.
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Reflection;
using System.Text;
using UnityEngine;

public class PigDriver : MonoBehaviour
{
    private void Update()
    {
        PigProbe.Drive(this);
    }
}

public static class PigProbe
{
    const int Every = 3;
    static StreamWriter writer;
    static int frames;
    static string[] lastNames = new string[0];
    static int driveState;
    static int driveLevel = -1;
    static bool driveAutostart = true;
    static bool configRead;
    static bool dumpRequested;
    static int dumpCount;
    static int reloadStep = -1;
    static int stopStep = -1;
    static bool reloadApplied;
    static bool stopApplied;
    static int stopAfterAt = -1;
    static int loadIndex = -1;
    static bool loadStarted;
    static bool levelStarted;
    static string datasetName;
    static bool datasetStarted;
    static bool datasetFailed;
    static UnityEngine.Object controllerPrefab;
    static int seed = 12345;
    static int captureFps;
    static int targetFps;
    static bool timePolicyLogged;
    static bool isolate;
    static int waitFrame;
    static int traceTicks;
    static int driveStep;
    static bool driveApplied;
    static int impulseStep = -1;
    static int[] touchParts = new int[0];
    static bool touchAll;
    static int touch2Step = -1;
    static int[] touch2Parts = new int[0];
    static bool touch2All;
    static bool touch2Applied;
    static int impulseBody;
    static Vector3 impulse;
    static bool impulseApplied;
    static int ropeImpulseStep = -1;
    static int ropeImpulseRope;
    static int ropeImpulseSegment;
    static Vector3 ropeImpulse;
    static bool ropeImpulseApplied;
    static object traceContraption;
    static int traceSamples;
    static bool traceActive;
    static Component[] traceParts;
    static StringBuilder traceBuffer;
    static float lastFixedTime = -1f;
    static float traceStartTime;

    static string LogPath()
    {
        try
        {
            string dir = Path.GetDirectoryName(Application.dataPath);
            return Path.Combine(dir, "pigprobe.log");
        }
        catch (Exception)
        {
            return "pigprobe.log";
        }
    }

    static void Open()
    {
        if (writer != null)
        {
            return;
        }
        writer = new StreamWriter(LogPath(), false);
        writer.AutoFlush = false;
        Write("=== PigProbe begin data=" + Application.dataPath);
    }

    static void Write(string line)
    {
        try
        {
            if (writer == null)
            {
                Open();
            }
            writer.WriteLine(line);
            writer.Flush();
        }
        catch (Exception)
        {
            writer = null;
        }
    }

    static object Get(object target, string name)
    {
        try
        {
            Type type = target.GetType();
            while (type != null)
            {
                PropertyInfo property = type.GetProperty(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (property != null)
                {
                    return property.GetValue(target, null);
                }
                FieldInfo field = type.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (field != null)
                {
                    return field.GetValue(target);
                }
                type = type.BaseType;
            }
        }
        catch (Exception)
        {
        }
        return null;
    }

    static string Number(float value)
    {
        return value.ToString("0.000", CultureInfo.InvariantCulture);
    }

    static string[] Snapshot(object contraption)
    {
        IList parts = Get(contraption, "Parts") as IList;
        if (parts == null)
        {
            return new string[0];
        }
        string[] names = new string[parts.Count];
        for (int i = 0; i < parts.Count; i++)
        {
            object part = parts[i];
            if (part == null)
            {
                names[i] = "null";
                continue;
            }
            Component component = part as Component;
            names[i] = component == null ? part.GetType().Name : component.name;
        }
        return names;
    }

    public static void Start(object contraption)
    {
        Write("START parts=" + Snapshot(contraption).Length + " frame=" + Time.frameCount);
        ReadConfig();
        ApplyTimePolicy();
    }

    public static void Dump(object contraption)
    {
        int limit = reloadStep > 0 ? 2 : 1;
        if (!dumpRequested || dumpCount >= limit)
        {
            return;
        }
        if (loadIndex >= 0 && !loadStarted)
        {
            return;
        }
        if (datasetName != null && !datasetStarted)
        {
            return;
        }
        dumpCount++;
        try
        {
            DumpCanonical(contraption);
        }
        catch (Exception error)
        {
            Write("DUMP ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    public static void Stop(object contraption)
    {
        Write("STOP parts=" + Snapshot(contraption).Length + " frame=" + Time.frameCount);
    }

    static string ConfigPath()
    {
        try
        {
            return Path.Combine(Path.GetDirectoryName(Application.dataPath), "pigdrive.txt");
        }
        catch (Exception)
        {
            return "pigdrive.txt";
        }
    }

    static void ReadConfig()
    {
        if (configRead)
        {
            return;
        }
        configRead = true;
        try
        {
            if (!File.Exists(ConfigPath()))
            {
                return;
            }
            string[] lines = File.ReadAllLines(ConfigPath());
            for (int i = 0; i < lines.Length; i++)
            {
                string line = lines[i].Trim();
                if (line.StartsWith("level=", StringComparison.Ordinal))
                {
                    int.TryParse(line.Substring(6), out driveLevel);
                }
                else if (line.StartsWith("autostart=", StringComparison.Ordinal))
                {
                    driveAutostart = line.Substring(10).Trim() != "0";
                }
                else if (line.StartsWith("dump=", StringComparison.Ordinal))
                {
                    dumpRequested = line.Substring(5).Trim() != "0";
                }
                else if (line.StartsWith("load=", StringComparison.Ordinal))
                {
                    int.TryParse(line.Substring(5), out loadIndex);
                }
                else if (line.StartsWith("dataset=", StringComparison.Ordinal))
                {
                    datasetName = line.Substring(8).Trim();
                }
                else if (line.StartsWith("seed=", StringComparison.Ordinal))
                {
                    int.TryParse(line.Substring(5), out seed);
                }
                else if (line.StartsWith("fps=", StringComparison.Ordinal))
                {
                    int.TryParse(line.Substring(4), out captureFps);
                }
                else if (line.StartsWith("target=", StringComparison.Ordinal))
                {
                    int.TryParse(line.Substring(7), out targetFps);
                }
                else if (line.StartsWith("isolate=", StringComparison.Ordinal))
                {
                    isolate = line.Substring(8).Trim() != "0";
                }
                else if (line.StartsWith("wait=", StringComparison.Ordinal))
                {
                    int.TryParse(line.Substring(5), out waitFrame);
                }
                else if (line.StartsWith("trace=", StringComparison.Ordinal))
                {
                    int.TryParse(line.Substring(6), out traceTicks);
                }
                else if (line.StartsWith("drive=", StringComparison.Ordinal))
                {
                    int.TryParse(line.Substring(6), out driveStep);
                }
                else if (line.StartsWith("reload=", StringComparison.Ordinal))
                {
                    int.TryParse(line.Substring(7), out reloadStep);
                }
                else if (line.StartsWith("stop=", StringComparison.Ordinal))
                {
                    int.TryParse(line.Substring(5), out stopStep);
                }
                else if (line.StartsWith("touch=", StringComparison.Ordinal))
                {
                    touchAll = line.Substring(6).Trim() == "all";
                    string[] fields = line.Substring(6).Split(',');
                    int count = 0;
                    int[] parsed = new int[fields.Length];
                    for (int f = 0; f < fields.Length; f++)
                    {
                        int index;
                        if (int.TryParse(fields[f].Trim(), out index))
                        {
                            parsed[count++] = index;
                        }
                    }
                    touchParts = new int[count];
                    Array.Copy(parsed, touchParts, count);
                }
                else if (line.StartsWith("touch2=", StringComparison.Ordinal))
                {
                    string[] fields = line.Substring(7).Split(',');
                    if (fields.Length >= 2)
                    {
                        int step;
                        if (int.TryParse(fields[0].Trim(), out step) && step > 0)
                        {
                            touch2Step = step;
                        }
                        string rest = fields[1].Trim();
                        touch2All = rest == "all";
                        List<int> indices = new List<int>();
                        if (!touch2All)
                        {
                            for (int f = 1; f < fields.Length; f++)
                            {
                                int index;
                                if (int.TryParse(fields[f].Trim(), out index))
                                {
                                    indices.Add(index);
                                }
                            }
                        }
                        touch2Parts = indices.ToArray();
                    }
                }
                else if (line.StartsWith("rope_impulse=", StringComparison.Ordinal))
                {
                    string[] fields = line.Substring(13).Split(',');
                    if (fields.Length >= 6)
                    {
                        int.TryParse(fields[0], out ropeImpulseStep);
                        int.TryParse(fields[1], out ropeImpulseRope);
                        int.TryParse(fields[2], out ropeImpulseSegment);
                        float fx = 0f;
                        float fy = 0f;
                        float fz = 0f;
                        float.TryParse(fields[3], NumberStyles.Float, CultureInfo.InvariantCulture, out fx);
                        float.TryParse(fields[4], NumberStyles.Float, CultureInfo.InvariantCulture, out fy);
                        float.TryParse(fields[5], NumberStyles.Float, CultureInfo.InvariantCulture, out fz);
                        ropeImpulse = new Vector3(fx, fy, fz);
                    }
                }
                else if (line.StartsWith("impulse=", StringComparison.Ordinal))
                {
                    string[] fields = line.Substring(8).Split(',');
                    if (fields.Length >= 5)
                    {
                        int.TryParse(fields[0], out impulseStep);
                        int.TryParse(fields[1], out impulseBody);
                        float fx = 0f;
                        float fy = 0f;
                        float fz = 0f;
                        float.TryParse(fields[2], NumberStyles.Float, CultureInfo.InvariantCulture, out fx);
                        float.TryParse(fields[3], NumberStyles.Float, CultureInfo.InvariantCulture, out fy);
                        float.TryParse(fields[4], NumberStyles.Float, CultureInfo.InvariantCulture, out fz);
                        impulse = new Vector3(fx, fy, fz);
                    }
                }
            }
            Write("DRIVE config level=" + driveLevel + " autostart=" + driveAutostart);
        }
        catch (Exception error)
        {
            Write("DRIVE config error " + error.Message);
        }
    }

    static void ApplyTimePolicy()
    {
        if (captureFps <= 0 && targetFps <= 0)
        {
            return;
        }
        try
        {
            QualitySettings.vSyncCount = 0;
            Application.targetFrameRate = targetFps > 0 ? targetFps : captureFps;
            Time.captureFramerate = captureFps > 0 ? captureFps : 0;
            if (!timePolicyLogged)
            {
                timePolicyLogged = true;
                Write("TIME capture=" + Time.captureFramerate + " target=" + Application.targetFrameRate
                    + " vsync=" + QualitySettings.vSyncCount + " dt=" + F(Time.deltaTime)
                    + " fixed_dt=" + F(Time.fixedDeltaTime));
            }
        }
        catch (Exception error)
        {
            Write("TIME ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static Type GameType(string name)
    {
        Type type = Type.GetType(name + ", Assembly-CSharp");
        if (type != null)
        {
            return type;
        }
        Assembly[] assemblies = AppDomain.CurrentDomain.GetAssemblies();
        for (int i = 0; i < assemblies.Length; i++)
        {
            type = assemblies[i].GetType(name);
            if (type != null)
            {
                return type;
            }
        }
        return null;
    }

    static object Static(Type type, string propertyName, string fieldName)
    {
        try
        {
            PropertyInfo property = type.GetProperty(propertyName, BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
            if (property != null)
            {
                return property.GetValue(null, null);
            }
            FieldInfo field = type.GetField(fieldName, BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
            return field == null ? null : field.GetValue(null);
        }
        catch (Exception)
        {
            return null;
        }
    }

    static void LoadByName(Type manager, object instance, int level)
    {
        try
        {
            MethodInfo load = manager.GetMethod("LoadLevel", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic, null, new Type[] { typeof(int) }, null);
            if (load == null)
            {
                Write("DRIVE missing GameManager.LoadLevel(int)");
                driveState = 3;
                return;
            }
            Write("DRIVE load level=" + level);
            DisableMenuManager();
            load.Invoke(instance, new object[] { level });
            driveState = 1;
        }
        catch (Exception error)
        {
            Exception inner = error.InnerException ?? error;
            Write("DRIVE load ERR " + inner.GetType().Name + " " + inner.Message);
            driveState = 3;
        }
    }

    static float ropeFixedTime = -1f;
    static bool background;
    static bool driverCreated;

    public static void Drive(object gameTime)
    {
        try
        {
            if (!driverCreated)
            {
                driverCreated = true;
                ReadConfig();
                ApplyTimePolicy();
                GameObject host = new GameObject("PigDriver");
                UnityEngine.Object.DontDestroyOnLoad(host);
                host.AddComponent(typeof(PigDriver));
                Application.runInBackground = true;
                Write("DRIVE driver created runInBackground=true");
                return;
            }
            if (driveState >= 3)
            {
                return;
            }
            if (Time.frameCount < 60 || Time.frameCount % 20 != 0)
            {
                return;
            }
            if (Time.frameCount % 300 == 0)
            {
                Type beat = GameType("GameManager");
                object beatInstance = beat == null ? null : Static(beat, "Instance", "m_instance");
                IList beatLevels = beatInstance == null ? null : Get(beatInstance, "m_levels") as IList;
                Write("BEAT state=" + driveState + " scene=" + Application.loadedLevelName + " levels=" + (beatLevels == null ? -1 : beatLevels.Count));
            }
            ReadConfig();
            if (loadIndex >= 0)
            {
                if (!loadStarted && Time.frameCount >= 120)
                {
                    loadStarted = true;
                    Write("LOAD Application.LoadLevel(" + loadIndex + ")");
                    try
                    {
                        Application.LoadLevel(loadIndex);
                        Write("LOAD done scene=" + Application.loadedLevel + " " + Application.loadedLevelName);
                    }
                    catch (Exception error)
                    {
                        Write("LOAD ERR " + error.GetType().Name + " " + error.Message);
                    }
                }
                driveState = 3;
                return;
            }
            if (driveLevel < 0)
            {
                driveState = 3;
                return;
            }
            if (driveState == 4)
            {
                Type manager4 = GameType("GameManager");
                object instance4 = manager4 == null ? null : Static(manager4, "Instance", "m_instance");
                IList levels4 = instance4 == null ? null : Get(instance4, "m_levels") as IList;
                if (levels4 != null && levels4.Count > 0)
                {
                    Write("DRIVE levels available=" + levels4.Count + " first=" + levels4[0]);
                    LoadByName(manager4, instance4, 0);
                }
                return;
            }
            if (driveState == 0)
            {
                Type manager = GameType("GameManager");
                if (manager == null)
                {
                    return;
                }
                PropertyInfo instanceProperty = manager.GetProperty("Instance", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
                FieldInfo instanceField = manager.GetField("m_instance", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
                object instance = instanceProperty != null ? instanceProperty.GetValue(null, null) : (instanceField != null ? instanceField.GetValue(null) : null);
                IList levels = instance == null ? null : Get(instance, "m_levels") as IList;
                if (levels == null || levels.Count == 0)
                {
                    MethodInfo open = manager.GetMethod("LoadLevelSelection", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic, null, new Type[] { typeof(string), typeof(bool) }, null);
                    Write("DRIVE levels empty, LoadLevelSelection via " + (open != null));
                    if (open != null)
                    {
                        open.Invoke(instance, new object[] { "Episode1LevelSelection", true });
                    }
                    driveState = 4;
                    return;
                }
                if (instance == null)
                {
                    if (Time.frameCount % 200 == 0)
                    {
                        Write("DRIVE waiting GameManager instance");
                    }
                    return;
                }
                MethodInfo load = manager.GetMethod("LoadLevel", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic, null, new Type[] { typeof(int) }, null);
                if (load == null)
                {
                    Write("DRIVE missing GameManager.LoadLevel(int)");
                    driveState = 3;
                    return;
                }
                Write("DRIVE load level=" + driveLevel + " scene=" + Application.loadedLevelName);
                load.Invoke(instance, new object[] { driveLevel });
                driveState = 1;
                return;
            }
            if (driveState == 1)
            {
                Write("DRIVE scene=" + Application.loadedLevelName + " waiting contraption");
                Type contraption = GameType("Contraption");
                if (contraption == null)
                {
                    return;
                }
                object found = UnityEngine.Object.FindObjectOfType(contraption);
                if (found == null)
                {
                    return;
                }
                Write("DRIVE contraption found in " + Application.loadedLevelName);
                if (!driveAutostart)
                {
                    driveState = 3;
                    return;
                }
                MethodInfo start = contraption.GetMethod("StartContraption", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (start == null)
                {
                    Write("DRIVE missing StartContraption");
                    driveState = 3;
                    return;
                }
                start.Invoke(found, null);
                Write("DRIVE StartContraption invoked");
                driveState = 2;
                return;
            }
            if (driveState == 2)
            {
                driveState = 3;
                Write("DRIVE scene=" + Application.loadedLevelName + " running");
            }
        }
        catch (Exception error)
        {
            Write("DRIVE ERR " + error.GetType().Name + " " + error.Message);
            driveState = 3;
        }
    }

    static string F(float value)
    {
        if (float.IsNaN(value) || float.IsInfinity(value))
        {
            return "null";
        }
        return value.ToString("R", CultureInfo.InvariantCulture);
    }

    static string Esc(string text)
    {
        if (text == null)
        {
            return string.Empty;
        }
        StringBuilder b = new StringBuilder(text.Length + 8);
        for (int i = 0; i < text.Length; i++)
        {
            char c = text[i];
            if (c == '"' || c == '\\')
            {
                b.Append('\\').Append(c);
            }
            else if (c == '\n')
            {
                b.Append("\\n");
            }
            else if (c == '\r')
            {
                b.Append("\\r");
            }
            else if (c == '\t')
            {
                b.Append("\\t");
            }
            else if (c < ' ')
            {
                b.Append("\\u").Append(((int)c).ToString("x4", CultureInfo.InvariantCulture));
            }
            else
            {
                b.Append(c);
            }
        }
        return b.ToString();
    }

    static void Key(StringBuilder b, string key)
    {
        b.Append('"').Append(Esc(key)).Append("\":");
    }

    static void Str(StringBuilder b, string value)
    {
        b.Append('"').Append(Esc(value)).Append('"');
    }

    static void Vec(StringBuilder b, Vector3 v)
    {
        b.Append('[').Append(F(v.x)).Append(',').Append(F(v.y)).Append(',').Append(F(v.z)).Append(']');
    }

    static void Quat(StringBuilder b, Quaternion q)
    {
        b.Append('[').Append(F(q.x)).Append(',').Append(F(q.y)).Append(',').Append(F(q.z)).Append(',').Append(F(q.w)).Append(']');
    }

    static void MaterialJson(StringBuilder b, PhysicMaterial m)
    {
        if (m == null)
        {
            b.Append("null");
            return;
        }
        b.Append('{');
        Key(b, "name"); Str(b, m.name); b.Append(',');
        Key(b, "dynamic"); b.Append(F(m.dynamicFriction)); b.Append(',');
        Key(b, "static"); b.Append(F(m.staticFriction)); b.Append(',');
        Key(b, "bounciness"); b.Append(F(m.bounciness)); b.Append(',');
        Key(b, "friction_combine"); b.Append(((int)m.frictionCombine).ToString(CultureInfo.InvariantCulture)); b.Append(',');
        Key(b, "bounce_combine"); b.Append(((int)m.bounceCombine).ToString(CultureInfo.InvariantCulture));
        b.Append('}');
    }

    static void StartLevelContraption()
    {
        Type managerType = GameType("LevelManager");
        if (managerType == null)
        {
            Write("LEVEL no LevelManager type");
            return;
        }
        UnityEngine.Object manager = UnityEngine.Object.FindObjectOfType(managerType);
        if (manager == null)
        {
            Write("LEVEL no LevelManager instance");
            return;
        }
        object asset = Get(manager, "m_oneStarContraption");
        if (asset == null)
        {
            Write("LEVEL no oneStarContraption");
            return;
        }
        StartContraptionAsset(asset as TextAsset);
    }

    static void StartDatasetContraption()
    {
        UnityEngine.Object[] all = Resources.LoadAll("MenuContraptions");
        TextAsset asset = null;
        for (int i = 0; i < all.Length; i++)
        {
            TextAsset candidate = all[i] as TextAsset;
            if (candidate != null && string.Equals(candidate.name, datasetName, StringComparison.Ordinal))
            {
                asset = candidate;
                break;
            }
        }
        if (asset == null)
        {
            string names = "";
            for (int i = 0; i < all.Length && i < 20; i++)
            {
                if (i > 0)
                {
                    names += ",";
                }
                names += all[i].name;
            }
            Write("DATASET not found " + datasetName + " pool=" + names);
            datasetFailed = true;
            return;
        }
        datasetStarted = true;
        StartContraptionAsset(asset);
    }

    static void StartContraptionAsset(TextAsset asset)
    {
        if (asset == null)
        {
            Write("CASE null asset");
            return;
        }
        if (controllerPrefab == null)
        {
            Write("CASE no controller prefab");
            return;
        }
        UnityEngine.Object instance = UnityEngine.Object.Instantiate(controllerPrefab, Vector3.zero, Quaternion.identity);
        Component controller = instance as Component;
        if (controller == null)
        {
            Write("CASE instantiate failed");
            return;
        }
        Type controllerType = GameType("MenuContraptionController");
        if (controllerType == null || !controllerType.IsInstanceOfType(controller))
        {
            Write("CASE no controller component");
            return;
        }
        if (Get(controller, "m_gameData") == null)
        {
            Type behaviour = GameType("WPFMonoBehaviour");
            PropertyInfo data = behaviour == null ? null : behaviour.GetProperty("gameData", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
            if (data != null)
            {
                object gameData = data.GetValue(null, null);
                if (gameData != null)
                {
                    SetField(controller, "m_gameData", gameData);
                }
            }
        }
        MethodInfo create = controllerType.GetMethod("CreateContraption", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic, null, new Type[] { typeof(TextAsset) }, null);
        if (create == null)
        {
            Write("CASE no CreateContraption");
            return;
        }
        try
        {
            UnityEngine.Random.seed = seed;
            Write("CASE seed=" + seed);
            object created = create.Invoke(controller, new object[] { asset });
            Write("CASE CreateContraption invoked");
            if ((driveStep > 0 || impulseStep > 0) && created != null)
            {
                traceContraption = created;
                InvokeContraption("TurnOffAllPoweredParts");
            }
        }
        catch (Exception error)
        {
            Write("CASE create ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static void SetField(object target, string name, object value)
    {
        try
        {
            Type type = target.GetType();
            while (type != null)
            {
                FieldInfo field = type.GetField(name, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
                if (field != null)
                {
                    field.SetValue(target, value);
                    return;
                }
                type = type.BaseType;
            }
        }
        catch (Exception)
        {
        }
    }

    static void AppendValue(StringBuilder line, string name, object value)
    {
        if (value == null)
        {
            return;
        }
        line.Append(' ').Append(name).Append('=');
        if (value is float)
        {
            line.Append(F((float)value));
        }
        else if (value is bool)
        {
            line.Append((bool)value ? '1' : '0');
        }
        else
        {
            line.Append(Convert.ToString(value, CultureInfo.InvariantCulture));
        }
    }

    static void LogPowerParts(object contraption)
    {
        try
        {
            IList parts = Get(contraption, "Parts") as IList;
            if (parts == null)
            {
                return;
            }
            IList components = Get(contraption, "m_connectedComponents") as IList;
            if (components != null)
            {
                for (int c = 0; c < components.Count; c++)
                {
                    StringBuilder power = new StringBuilder();
                    power.Append("COMPONENT c").Append(c);
                    AppendValue(power, "enginePower", Get(components[c], "enginePower"));
                    AppendValue(power, "powerConsumption", Get(components[c], "powerConsumption"));
                    Write(power.ToString());
                }
            }
            for (int i = 0; i < parts.Count; i++)
            {
                Component part = parts[i] as Component;
                if (part == null)
                {
                    continue;
                }
                StringBuilder line = new StringBuilder();
                line.Append("POWER p").Append(i).Append(' ').Append(part.GetType().Name).Append(' ').Append(part.name);
                AppendValue(line, "id", part.GetInstanceID());
                Rigidbody body = part.rigidbody;
                if (body != null)
                {
                    AppendValue(line, "m", body.mass);
                }
                AppendValue(line, "m_force", Get(part, "m_force"));
                AppendValue(line, "m_boostForce", Get(part, "m_boostForce"));
                AppendValue(line, "m_maximumSpeed", Get(part, "m_maximumSpeed"));
                AppendValue(line, "m_defaultSpeed", Get(part, "m_defaultSpeed"));
                AppendValue(line, "m_forceDirection", Get(part, "m_forceDirection"));
                AppendValue(line, "m_powerConsumption", Get(part, "m_powerConsumption"));
                AppendValue(line, "m_enginePower", Get(part, "m_enginePower"));
                AppendValue(line, "m_maximumForce", Get(part, "m_maximumForce"));
                AppendValue(line, "powerFactor", Get(part, "powerFactor"));
                AppendValue(line, "m_enabled", Get(part, "m_enabled"));
                AppendValue(line, "m_maximumRotationSpeed", Get(part, "m_maximumRotationSpeed"));
                AppendValue(line, "cc", Get(part, "ConnectedComponent"));
                Write(line.ToString());
            }
        }
        catch (Exception error)
        {
            Write("POWER ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    public static void Initialize(object part)
    {
        try
        {
            Component component = part as Component;
            if (component == null)
            {
                return;
            }
            object contraption = Get(component, "contraption");
            int index = PartIndex(contraption, component);
            object connected = Get(component, "ConnectedComponent");
            int cc = connected is int ? (int)connected : -1;
            StringBuilder line = new StringBuilder();
            line.Append("INIT p").Append(index).Append(' ').Append(component.GetType().Name).Append(' ').Append(component.name);
            AppendValue(line, "id", component.GetInstanceID());
            AppendValue(line, "m_force", Get(component, "m_force"));
            AppendValue(line, "m_boostForce", Get(component, "m_boostForce"));
            AppendValue(line, "m_defaultSpeed", Get(component, "m_defaultSpeed"));
            AppendValue(line, "m_powerConsumption", Get(component, "m_powerConsumption"));
            AppendValue(line, "cc", connected);
            IList components = contraption == null ? null : Get(contraption, "m_connectedComponents") as IList;
            if (components != null && cc >= 0 && cc < components.Count)
            {
                AppendValue(line, "enginePower", Get(components[cc], "enginePower"));
                AppendValue(line, "powerConsumption", Get(components[cc], "powerConsumption"));
            }
            Write(line.ToString());
        }
        catch (Exception error)
        {
            Write("INIT ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static int PartIndex(object contraption, Component component)
    {
        IList parts = contraption == null ? null : Get(contraption, "Parts") as IList;
        if (parts == null || component == null)
        {
            return -1;
        }
        for (int i = 0; i < parts.Count; i++)
        {
            if (SameObject(parts[i] as Component, component))
            {
                return i;
            }
        }
        return -1;
    }

    public static void Force(object part, Vector3 force)
    {
        try
        {
            Component component = part as Component;
            if (component == null)
            {
                return;
            }
            object contraption = Get(component, "contraption");
            Rigidbody body = component.rigidbody;
            Vector3 velocity = body == null ? Vector3.zero : body.velocity;
            Vector3 direction = component.transform.right;
            object lastDirection = Get(component, "m_lastForceDirection");
            Vector3 world = ForceDirection(component);
            StringBuilder line = new StringBuilder();
            line.Append("FORCE p").Append(PartIndex(contraption, component)).Append(' ').Append(component.GetType().Name);
            AppendValue(line, "t", Time.fixedTime);
            line.Append(" fv=").Append(F(force.x)).Append(',').Append(F(force.y)).Append(',').Append(F(force.z));
            line.Append(" v=").Append(F(velocity.x)).Append(',').Append(F(velocity.y)).Append(',').Append(F(velocity.z));
            line.Append(" right=").Append(F(direction.x)).Append(',').Append(F(direction.y)).Append(',').Append(F(direction.z));
            if (lastDirection is Vector3)
            {
                Vector3 dir = (Vector3)lastDirection;
                line.Append(" dir=").Append(F(dir.x)).Append(',').Append(F(dir.y)).Append(',').Append(F(dir.z));
            }
            AppendValue(line, "thrust", Get(component, "m_thrust"));
            AppendValue(line, "maxF", Get(component, "m_maximumForce"));
            AppendValue(line, "maxV", Get(component, "m_maximumSpeed"));
            AppendValue(line, "timer", Get(component, "m_thrustTimer"));
            AppendValue(line, "m_force", Get(component, "m_force"));
            AppendValue(line, "m_boostForce", Get(component, "m_boostForce"));
            AppendValue(line, "m_ignitionTime", Get(component, "m_ignitionTime"));
            AppendValue(line, "m_boostDuration", Get(component, "m_boostDuration"));
            AppendValue(line, "m_boostEndDuration", Get(component, "m_boostEndDuration"));
            object contact = Get(component, "colliderRigidbody");
            Rigidbody contactBody = contact as Rigidbody;
            if (contactBody != null)
            {
                Vector3 contactVelocity = contactBody.velocity;
                line.Append(" cv=").Append(F(contactVelocity.x)).Append(',').Append(F(contactVelocity.y)).Append(',').Append(F(contactVelocity.z));
            }
            AppendValue(line, "m_enabled", Get(component, "m_enabled"));
            AppendValue(line, "m_isRotor", Get(component, "m_isRotor"));
            AppendValue(line, "m_forceDirection", Get(component, "m_forceDirection"));
            object rotorTarget = Get(component, "m_rotorTargetDirection");
            if (rotorTarget is Vector3)
            {
                Vector3 target = (Vector3)rotorTarget;
                line.Append(" rotor=").Append(F(target.x)).Append(',').Append(F(target.y)).Append(',').Append(F(target.z));
            }
            object forceDirection = Get(component, "m_forceDirection");
            if (forceDirection != null && forceDirection.ToString() == "Left")
            {
                Vector3 origin = component.transform.position;
                origin.z = 0f;
                RaycastHit hit;
                float distance = Physics.Raycast(origin, -world, out hit, 1f) ? hit.distance : -1f;
                line.Append(" cast=").Append(F(distance));
            }
            object started = Get(component, "m_timeBoostStarted");
            if (started is float)
            {
                line.Append(" since=").Append(F(Time.time - (float)started));
            }
            line.Append(" fdir=").Append(F(world.x)).Append(',').Append(F(world.y)).Append(',').Append(F(world.z));
            Write(line.ToString());
        }
        catch (Exception error)
        {
            Write("FORCE ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    // Balloon::FixedUpdate hands the lift vector straight to Rigidbody::AddForce (no call-site
    // position). m_direction is used as stored, not transform-relative, so the logged fdir is the
    // raw field: fv = LimitForceForSpeed(m_force, fdir) * fdir.
    public static void BalloonForce(object part, object body, Vector3 force, int site)
    {
        try
        {
            Component component = part as Component;
            if (component == null)
            {
                return;
            }
            object contraption = Get(component, "contraption");
            Rigidbody rigidbody = body as Rigidbody;
            Vector3 velocity = rigidbody == null ? Vector3.zero : rigidbody.velocity;
            object stored = Get(component, "m_direction");
            Vector3 direction = stored is Vector3 ? (Vector3)stored : Vector3.up;
            StringBuilder line = new StringBuilder();
            line.Append("FORCE p").Append(PartIndex(contraption, component)).Append(' ').Append(component.GetType().Name);
            AppendValue(line, "t", Time.fixedTime);
            line.Append(" fv=").Append(F(force.x)).Append(',').Append(F(force.y)).Append(',').Append(F(force.z));
            line.Append(" v=").Append(F(velocity.x)).Append(',').Append(F(velocity.y)).Append(',').Append(F(velocity.z));
            line.Append(" fdir=").Append(F(direction.x)).Append(',').Append(F(direction.y)).Append(',').Append(F(direction.z));
            AppendValue(line, "m_force", Get(component, "m_force"));
            AppendValue(line, "maxV", Get(component, "m_maximumSpeed"));
            AppendValue(line, "m_popped", Get(component, "m_popped"));
            Write(line.ToString());
        }
        catch (Exception error)
        {
            Write("FORCE ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    // Sandbag::Drop fires two one-shot impulses: +5·up on the spring's connectedBody (site 0) and
    // −4·up on the sandbag itself (site 1). OnTouch is the only caller, so this only logs on drop.
    public static void SandbagDrop(object part, object body, Vector3 force, int site)
    {
        try
        {
            Component component = part as Component;
            if (component == null)
            {
                return;
            }
            object contraption = Get(component, "contraption");
            StringBuilder line = new StringBuilder();
            line.Append("FORCE p").Append(PartIndex(contraption, component)).Append(' ').Append(component.GetType().Name);
            AppendValue(line, "t", Time.fixedTime);
            line.Append(" fv=").Append(F(force.x)).Append(',').Append(F(force.y)).Append(',').Append(F(force.z));
            AppendValue(line, "site", site);
            Write(line.ToString());
        }
        catch (Exception error)
        {
            Write("FORCE ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    // TNT::AddExplosionForce hands one impulse per hit collider to Rigidbody::AddForce:
    // value = forceFactor * m_explosionImpulse / max(d, 1)^1.5, scaled by mass/0.4 below 0.4
    // (1.1.0 also scales by mass below 0.1). forceFactor is the method argument itself, so the
    // logged inputs and the logged vector belong to the same call.
    public static void TntForce(object part, float forceFactor, object body, Vector3 force)
    {
        try
        {
            Component component = part as Component;
            Rigidbody rigidbody = body as Rigidbody;
            if (component == null || rigidbody == null)
            {
                return;
            }
            object contraption = Get(component, "contraption");
            Vector3 delta = rigidbody.transform.position - component.transform.position;
            StringBuilder line = new StringBuilder();
            line.Append("FORCE p").Append(PartIndex(contraption, component)).Append(' ').Append(component.GetType().Name);
            AppendValue(line, "t", Time.fixedTime);
            line.Append(" fv=").Append(F(force.x)).Append(',').Append(F(force.y)).Append(',').Append(F(force.z));
            line.Append(" delta=").Append(F(delta.x)).Append(',').Append(F(delta.y)).Append(',').Append(F(delta.z));
            AppendValue(line, "factor", forceFactor);
            AppendValue(line, "m_explosionImpulse", Get(component, "m_explosionImpulse"));
            AppendValue(line, "mass", rigidbody.mass);
            Write(line.ToString());
        }
        catch (Exception error)
        {
            Write("FORCE ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    // Entry snapshot of BasePart.WindVelocity. Tail/Wings/Umbrella read it at the top of
    // FixedUpdate and clear it in the same step, so the force-site rows only see zero.
    public static void WindInput(object part)
    {
        try
        {
            Component component = part as Component;
            if (component == null)
            {
                return;
            }
            object contraption = Get(component, "contraption");
            Vector3 wind = Vector3.zero;
            object value = Get(component, "WindVelocity");
            if (value is Vector3)
            {
                wind = (Vector3)value;
            }
            StringBuilder line = new StringBuilder();
            line.Append("FORCEIN p").Append(PartIndex(contraption, component)).Append(' ').Append(component.GetType().Name);
            AppendValue(line, "t", Time.fixedTime);
            line.Append(" wind=").Append(F(wind.x)).Append(',').Append(F(wind.y)).Append(',').Append(F(wind.z));
            Write(line.ToString());
        }
        catch (Exception error)
        {
            Write("FORCEIN ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    // Generic per-call-site force logging for sources without a dedicated hook. The site
    // ordinal counts AddForce / AddForceAtPosition calls in IL order inside the method.
    public static void ForceSite(object part, object body, Vector3 force, int site)
    {
        LogForceSite(part, body, force, Vector3.zero, false, site);
    }

    public static void ForceSiteAt(object part, object body, Vector3 force, Vector3 position, int site)
    {
        LogForceSite(part, body, force, position, true, site);
    }

    static void LogForceSite(object part, object body, Vector3 force, Vector3 position, bool atPosition, int site)
    {
        try
        {
            Component component = part as Component;
            if (component == null)
            {
                return;
            }
            Rigidbody rigidbody = body as Rigidbody;
            object contraption = Get(component, "contraption");
            Vector3 velocity = rigidbody == null ? Vector3.zero : rigidbody.velocity;
            Transform transform = component.transform;
            Vector3 right = transform.right;
            Vector3 up = transform.up;
            Vector3 forward = transform.forward;
            StringBuilder line = new StringBuilder();
            line.Append("FORCE p").Append(PartIndex(contraption, component)).Append(' ').Append(component.GetType().Name);
            AppendValue(line, "t", Time.fixedTime);
            AppendValue(line, "site", site);
            line.Append(" fv=").Append(F(force.x)).Append(',').Append(F(force.y)).Append(',').Append(F(force.z));
            line.Append(" v=").Append(F(velocity.x)).Append(',').Append(F(velocity.y)).Append(',').Append(F(velocity.z));
            line.Append(" right=").Append(F(right.x)).Append(',').Append(F(right.y)).Append(',').Append(F(right.z));
            line.Append(" up=").Append(F(up.x)).Append(',').Append(F(up.y)).Append(',').Append(F(up.z));
            line.Append(" forward=").Append(F(forward.x)).Append(',').Append(F(forward.y)).Append(',').Append(F(forward.z));
            if (atPosition)
            {
                line.Append(" at=").Append(F(position.x)).Append(',').Append(F(position.y)).Append(',').Append(F(position.z));
            }
            AppendValue(line, "dt", Time.fixedDeltaTime);
            AppendValue(line, "maxF", Get(component, "m_maximumForce"));
            AppendValue(line, "m_force", Get(component, "m_force"));
            AppendValue(line, "m_enabled", Get(component, "m_enabled"));
            AppendValue(line, "m_open", Get(component, "m_open"));
            AppendValue(line, "m_timer", Get(component, "m_timer"));
            AppendValue(line, "m_moveTime", Get(component, "m_moveTime"));
            AppendValue(line, "m_isConnected", Get(component, "m_isConnected"));
            AppendValue(line, "m_hasPower", Get(component, "m_hasPower"));
            AppendValue(line, "liftConstant", Get(component, "liftConstant"));
            AppendValue(line, "flipped", Get(component, "m_flipped"));
            AppendValue(line, "isInWater", Get(component, "isInWater"));
            object handle = Get(component, "windDirectionHandle");
            if (handle is Vector3)
            {
                Vector3 direction = (Vector3)handle;
                line.Append(" wdir=").Append(F(direction.x)).Append(',').Append(F(direction.y)).Append(',').Append(F(direction.z));
                Vector3 place = transform.position;
                line.Append(" pos=").Append(F(place.x)).Append(',').Append(F(place.y)).Append(',').Append(F(place.z));
            }
            AppendValue(line, "m_windPowerFactor", Get(component, "m_windPowerFactor"));
            AppendValue(line, "windEnabled", Get(component, "windEnabled"));
            Write(line.ToString());
        }
        catch (Exception error)
        {
            Write("FORCE ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static Vector3 ForceDirection(Component part)
    {
        try
        {
            object direction = Get(part, "m_direction");
            if (direction is Vector3)
            {
                return part.transform.TransformDirection((Vector3)direction);
            }
            object forceDirection = Get(part, "m_forceDirection");
            Type basePart = GameType("BasePart");
            MethodInfo method = basePart == null ? null : basePart.GetMethod(
                "GetDirectionVector", BindingFlags.Static | BindingFlags.Public | BindingFlags.NonPublic);
            if (forceDirection == null || method == null)
            {
                return Vector3.zero;
            }
            object vector = method.Invoke(null, new object[] { forceDirection });
            return vector is Vector3 ? part.transform.TransformDirection((Vector3)vector) : Vector3.zero;
        }
        catch (Exception)
        {
            return Vector3.zero;
        }
    }

    static bool SameObject(UnityEngine.Object left, UnityEngine.Object right)
    {
        return left != null && right != null && left.GetInstanceID() == right.GetInstanceID();
    }

    static void DisableMenuManager()
    {
        try
        {
            Type managerType = GameType("MenuContraptionManager");
            UnityEngine.Object manager = managerType == null ? null : UnityEngine.Object.FindObjectOfType(managerType);
            Behaviour managerBehaviour = manager as Behaviour;
            if (managerBehaviour != null)
            {
                managerBehaviour.enabled = false;
            }
        }
        catch (Exception)
        {
        }
    }

    static void DestroyOtherContraptions(object keep)
    {
        try
        {
            DisableMenuManager();
            Type type = GameType("Contraption");
            if (type == null)
            {
                return;
            }
            Component keepComponent = keep as Component;
            UnityEngine.Object[] found = UnityEngine.Object.FindObjectsOfType(type);
            for (int i = 0; i < found.Length; i++)
            {
                Component current = found[i] as Component;
                if (current == null || SameObject(current, keepComponent))
                {
                    continue;
                }
                IList parts = Get(current, "Parts") as IList;
                int destroyed = 0;
                if (parts != null)
                {
                    for (int p = 0; p < parts.Count; p++)
                    {
                        Component part = parts[p] as Component;
                        if (part == null)
                        {
                            continue;
                        }
                        part.gameObject.active = false;
                        UnityEngine.Object.Destroy(part.gameObject);
                        destroyed++;
                    }
                }
                Write("ISOLATE destroy " + current.name + " parts=" + destroyed);
                UnityEngine.Object.Destroy(current.gameObject);
            }
        }
        catch (Exception error)
        {
            Write("ISOLATE ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static List<Rigidbody> RopeSegments(object rope)
    {
        List<Rigidbody> segments = new List<Rigidbody>();
        IList nodes = Get(rope, "m_nodes") as IList;
        if (nodes == null)
        {
            return segments;
        }
        for (int i = 0; i < nodes.Count; i++)
        {
            object node = nodes[i];
            object owner = node == null ? null : Get(node, "gameObject");
            GameObject go = owner as GameObject;
            Rigidbody body = go == null ? null : go.rigidbody;
            if (body != null)
            {
                segments.Add(body);
            }
        }
        return segments;
    }

    static int RopeIndex(object rope, object contraption)
    {
        IList ropes = Get(contraption, "m_ropes") as IList;
        if (ropes == null)
        {
            return -1;
        }
        for (int i = 0; i < ropes.Count; i++)
        {
            if (ReferenceEquals(ropes[i], rope))
            {
                return i;
            }
        }
        return -1;
    }

    public static void MotorSpeed(object part, float speed)
    {
        try
        {
            Component component = part as Component;
            if (component == null)
            {
                return;
            }
            object contraption = Get(component, "contraption");
            StringBuilder line = new StringBuilder();
            line.Append("MOTORSPEED p").Append(PartIndex(contraption, component));
            AppendValue(line, "t", Time.fixedTime);
            AppendValue(line, "speed", speed);
            Rigidbody body = component.rigidbody;
            if (body != null)
            {
                Vector3 velocity = body.velocity;
                line.Append(" v=").Append(F(velocity.x)).Append(',').Append(F(velocity.y)).Append(',').Append(F(velocity.z));
            }
            object contact = Get(component, "colliderRigidbody");
            Rigidbody contactBody = contact as Rigidbody;
            if (contactBody != null)
            {
                Vector3 velocity = contactBody.velocity;
                line.Append(" cv=").Append(F(velocity.x)).Append(',').Append(F(velocity.y)).Append(',').Append(F(velocity.z));
            }
            Write(line.ToString());
        }
        catch (Exception error)
        {
            Write("MOTORSPEED ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    public static void RopeForce(object rope, object body, Vector3 force, int site)
    {
        try
        {
            Component ropeComponent = rope as Component;
            Rigidbody rigidbody = body as Rigidbody;
            if (ropeComponent == null || rigidbody == null)
            {
                return;
            }
            object contraption = Get(ropeComponent, "contraption");
            List<Rigidbody> segments = RopeSegments(ropeComponent);
            int segment = -1;
            for (int i = 0; i < segments.Count; i++)
            {
                if (segments[i] == rigidbody)
                {
                    segment = i;
                    break;
                }
            }
            StringBuilder line = new StringBuilder();
            line.Append("SEGFORCE r").Append(RopeIndex(ropeComponent, contraption));
            AppendValue(line, "t", Time.fixedTime);
            AppendValue(line, "site", site);
            AppendValue(line, "seg", segment);
            line.Append(" fv=").Append(F(force.x)).Append(',').Append(F(force.y)).Append(',').Append(F(force.z));
            Write(line.ToString());
        }
        catch (Exception error)
        {
            Write("SEGFORCE ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static void LogRopes(object contraption)
    {
        try
        {
            IList ropes = Get(contraption, "m_ropes") as IList;
            if (ropes == null)
            {
                return;
            }
            for (int r = 0; r < ropes.Count; r++)
            {
                object rope = ropes[r];
                if (rope == null)
                {
                    continue;
                }
                List<Rigidbody> segments = RopeSegments(rope);
                if (segments.Count < 2)
                {
                    continue;
                }
                float total = 0f;
                float min = float.MaxValue;
                float max = 0f;
                for (int i = 1; i < segments.Count; i++)
                {
                    float distance = Vector3.Distance(segments[i].position, segments[i - 1].position);
                    total += distance;
                    if (distance < min) min = distance;
                    if (distance > max) max = distance;
                }
                StringBuilder line = new StringBuilder();
                line.Append("ROPE r").Append(r);
                AppendValue(line, "t", Time.fixedTime);
                AppendValue(line, "n", segments.Count);
                AppendValue(line, "total", total);
                AppendValue(line, "stretch", Get(rope, "m_previousStretchFactor"));
                AppendValue(line, "cut", Get(rope, "m_ropeCut"));
                AppendValue(line, "dmin", min);
                AppendValue(line, "dmax", max);
                line.Append(" pos=");
                for (int i = 0; i < segments.Count; i++)
                {
                    if (i > 0) line.Append('|');
                    Vector3 p = segments[i].position;
                    line.Append(F(p.x)).Append(',').Append(F(p.y)).Append(',').Append(F(p.z));
                }
                line.Append(" vel=");
                for (int i = 0; i < segments.Count; i++)
                {
                    if (i > 0) line.Append('|');
                    Vector3 v = segments[i].velocity;
                    line.Append(F(v.x)).Append(',').Append(F(v.y)).Append(',').Append(F(v.z));
                }
                line.Append(" drag=");
                for (int i = 0; i < segments.Count; i++)
                {
                    if (i > 0) line.Append('|');
                    line.Append(F(segments[i].drag));
                }
                line.Append(" left=").Append(PartIndex(contraption, Get(rope, "m_leftPart") as Component));
                line.Append(" right=").Append(PartIndex(contraption, Get(rope, "m_rightPart") as Component));
                AppendValue(line, "cut_at", Get(rope, "m_cutIndex"));
                Write(line.ToString());
            }
        }
        catch (Exception error)
        {
            Write("ROPE ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static void DumpCanonical(object contraption)
    {
        IList parts = Get(contraption, "Parts") as IList;
        if (parts == null)
        {
            Write("DUMP no Parts");
            return;
        }
        LogPowerParts(contraption);
        Dictionary<Rigidbody, string> bodyIds = new Dictionary<Rigidbody, string>();
        for (int i = 0; i < parts.Count; i++)
        {
            Component part = parts[i] as Component;
            if (part != null && part.rigidbody != null)
            {
                bodyIds[part.rigidbody] = "p" + i.ToString(CultureInfo.InvariantCulture);
            }
        }

        StringBuilder b = new StringBuilder(1 << 16);
        b.Append('{');
        Key(b, "meta"); b.Append('{');
        Key(b, "unity"); Str(b, Application.unityVersion); b.Append(',');
        Key(b, "frame"); b.Append(Time.frameCount.ToString(CultureInfo.InvariantCulture));
        b.Append("},");

        Key(b, "globals"); b.Append('{');
        Key(b, "fixed_dt"); b.Append(F(Time.fixedDeltaTime)); b.Append(',');
        Key(b, "max_dt"); b.Append(F(Time.maximumDeltaTime)); b.Append(',');
        Key(b, "time_scale"); b.Append(F(Time.timeScale)); b.Append(',');
        Key(b, "gravity"); Vec(b, Physics.gravity); b.Append(',');
        Key(b, "solver_iterations"); b.Append(Physics.solverIterationCount.ToString(CultureInfo.InvariantCulture)); b.Append(',');
        Key(b, "sleep_velocity"); b.Append(F(Physics.sleepVelocity)); b.Append(',');
        Key(b, "sleep_angular_velocity"); b.Append(F(Physics.sleepAngularVelocity)); b.Append(',');
        Key(b, "max_angular_velocity"); b.Append(F(Physics.maxAngularVelocity)); b.Append(',');
        Key(b, "min_penetration"); b.Append(F(Physics.minPenetrationForPenalty)); b.Append(',');
        Key(b, "bounce_threshold"); b.Append(F(Physics.bounceThreshold));
        b.Append("},");

        Key(b, "bodies"); b.Append('[');
        for (int i = 0; i < parts.Count; i++)
        {
            if (i > 0) b.Append(',');
            Component part = parts[i] as Component;
            b.Append('{');
            Key(b, "id"); Str(b, "p" + i.ToString(CultureInfo.InvariantCulture)); b.Append(',');
            Key(b, "name"); Str(b, part == null ? "<null>" : part.name); b.Append(',');
            Key(b, "type"); Str(b, part == null ? "<null>" : part.GetType().Name); b.Append(',');
            object kind = part == null ? null : Get(part, "m_partType");
            Key(b, "part_type"); Str(b, kind == null ? "?" : kind.ToString()); b.Append(',');
            Key(b, "layer"); b.Append((part == null ? 0 : part.gameObject.layer).ToString(CultureInfo.InvariantCulture)); b.Append(',');
            if (part != null)
            {
                Key(b, "pos"); Vec(b, part.transform.position); b.Append(',');
                Key(b, "rot"); Quat(b, part.transform.rotation); b.Append(',');
                Key(b, "scale"); Vec(b, part.transform.localScale); b.Append(',');
            }
            Rigidbody body = part == null ? null : part.rigidbody;
            Key(b, "rb"); b.Append(body != null ? "true" : "false");
            if (body != null)
            {
                b.Append(',');
                Key(b, "mass"); b.Append(F(body.mass)); b.Append(',');
                Key(b, "drag"); b.Append(F(body.drag)); b.Append(',');
                Key(b, "angular_drag"); b.Append(F(body.angularDrag)); b.Append(',');
                Key(b, "constraints"); b.Append(((int)body.constraints).ToString(CultureInfo.InvariantCulture)); b.Append(',');
                Key(b, "kinematic"); b.Append(body.isKinematic ? "true" : "false"); b.Append(',');
                Key(b, "interpolation"); b.Append(((int)body.interpolation).ToString(CultureInfo.InvariantCulture));
            }
            b.Append('}');
        }
        b.Append("],");

        Key(b, "colliders"); b.Append('[');
        bool firstCollider = true;
        for (int i = 0; i < parts.Count; i++)
        {
            Component part = parts[i] as Component;
            if (part == null) continue;
            Component[] colliders = part.GetComponentsInChildren(typeof(Collider));
            for (int j = 0; j < colliders.Length; j++)
            {
                Collider c = colliders[j] as Collider;
                if (c == null) continue;
                if (!firstCollider) b.Append(',');
                firstCollider = false;
                b.Append('{');
                Key(b, "id"); Str(b, "p" + i.ToString(CultureInfo.InvariantCulture) + ".c" + j.ToString(CultureInfo.InvariantCulture)); b.Append(',');
                Key(b, "body"); Str(b, "p" + i.ToString(CultureInfo.InvariantCulture)); b.Append(',');
                Key(b, "type"); Str(b, c.GetType().Name); b.Append(',');
                Key(b, "enabled"); b.Append(c.enabled ? "true" : "false"); b.Append(',');
                Key(b, "trigger"); b.Append(c.isTrigger ? "true" : "false"); b.Append(',');
                Key(b, "bounds_center"); Vec(b, c.bounds.center); b.Append(',');
                Key(b, "bounds_size"); Vec(b, c.bounds.size); b.Append(',');
                BoxCollider box = c as BoxCollider;
                if (box != null)
                {
                    Key(b, "size"); Vec(b, box.size); b.Append(',');
                    Key(b, "center"); Vec(b, box.center); b.Append(',');
                }
                SphereCollider sphere = c as SphereCollider;
                if (sphere != null)
                {
                    Key(b, "radius"); b.Append(F(sphere.radius)); b.Append(',');
                    Key(b, "center"); Vec(b, sphere.center); b.Append(',');
                }
                CapsuleCollider capsule = c as CapsuleCollider;
                if (capsule != null)
                {
                    Key(b, "radius"); b.Append(F(capsule.radius)); b.Append(',');
                    Key(b, "height"); b.Append(F(capsule.height)); b.Append(',');
                    Key(b, "direction"); b.Append(capsule.direction.ToString(CultureInfo.InvariantCulture)); b.Append(',');
                    Key(b, "center"); Vec(b, capsule.center); b.Append(',');
                }
                MeshCollider mesh = c as MeshCollider;
                if (mesh != null)
                {
                    Key(b, "convex"); b.Append(mesh.convex ? "true" : "false"); b.Append(',');
                }
                Key(b, "material"); MaterialJson(b, c.sharedMaterial);
                b.Append('}');
            }
        }
        b.Append("],");

        Key(b, "materials"); b.Append('{');
        List<string> materialNames = new List<string>();
        Dictionary<string, PhysicMaterial> materialMap = new Dictionary<string, PhysicMaterial>();
        for (int i = 0; i < parts.Count; i++)
        {
            Component part = parts[i] as Component;
            if (part == null) continue;
            Component[] colliders = part.GetComponentsInChildren(typeof(Collider));
            for (int j = 0; j < colliders.Length; j++)
            {
                Collider c = colliders[j] as Collider;
                if (c == null || c.sharedMaterial == null) continue;
                string name = c.sharedMaterial.name;
                if (!materialMap.ContainsKey(name))
                {
                    materialMap[name] = c.sharedMaterial;
                    materialNames.Add(name);
                }
            }
        }
        materialNames.Sort(StringComparer.Ordinal);
        for (int i = 0; i < materialNames.Count; i++)
        {
            if (i > 0) b.Append(',');
            Str(b, materialNames[i]); b.Append(':');
            MaterialJson(b, materialMap[materialNames[i]]);
        }
        b.Append("},");

        Key(b, "joints"); b.Append('[');
        bool firstJoint = true;
        for (int i = 0; i < parts.Count; i++)
        {
            Component part = parts[i] as Component;
            if (part == null) continue;
            Component[] joints = part.GetComponents(typeof(Joint));
            for (int j = 0; j < joints.Length; j++)
            {
                Joint joint = joints[j] as Joint;
                if (joint == null) continue;
                if (!firstJoint) b.Append(',');
                firstJoint = false;
                b.Append('{');
                Key(b, "id"); Str(b, "p" + i.ToString(CultureInfo.InvariantCulture) + ".j" + j.ToString(CultureInfo.InvariantCulture)); b.Append(',');
                Key(b, "type"); Str(b, joint.GetType().Name); b.Append(',');
                Key(b, "a"); Str(b, "p" + i.ToString(CultureInfo.InvariantCulture)); b.Append(',');
                Key(b, "b");
                if (joint.connectedBody != null && bodyIds.ContainsKey(joint.connectedBody))
                {
                    Str(b, bodyIds[joint.connectedBody]);
                }
                else
                {
                    b.Append("null");
                }
                b.Append(',');
                Key(b, "anchor"); Vec(b, joint.anchor); b.Append(',');
                Key(b, "axis"); Vec(b, joint.axis); b.Append(',');
                Key(b, "break_force"); b.Append(F(joint.breakForce)); b.Append(',');
                Key(b, "break_torque"); b.Append(F(joint.breakTorque));
                HingeJoint hinge = joint as HingeJoint;
                if (hinge != null)
                {
                    b.Append(',');
                    Key(b, "use_limits"); b.Append(hinge.useLimits ? "true" : "false"); b.Append(',');
                    Key(b, "limits"); b.Append('{');
                    Key(b, "min"); b.Append(F(hinge.limits.min)); b.Append(',');
                    Key(b, "max"); b.Append(F(hinge.limits.max)); b.Append(',');
                    Key(b, "min_bounce"); b.Append(F(hinge.limits.minBounce)); b.Append(',');
                    Key(b, "max_bounce"); b.Append(F(hinge.limits.maxBounce));
                    b.Append('}');
                }
                SpringJoint spring = joint as SpringJoint;
                if (spring != null)
                {
                    b.Append(',');
                    Key(b, "spring"); b.Append('{');
                    Key(b, "spring"); b.Append(F(spring.spring)); b.Append(',');
                    Key(b, "damper"); b.Append(F(spring.damper)); b.Append(',');
                    Key(b, "min"); b.Append(F(spring.minDistance)); b.Append(',');
                    Key(b, "max"); b.Append(F(spring.maxDistance));
                    b.Append('}');
                }
                ConfigurableJoint configurable = joint as ConfigurableJoint;
                if (configurable != null)
                {
                    SoftJointLimit linear = configurable.linearLimit;
                    StringBuilder log = new StringBuilder();
                    log.Append("JOINT p").Append(i.ToString(CultureInfo.InvariantCulture));
                    log.Append(".j").Append(j.ToString(CultureInfo.InvariantCulture));
                    log.Append(" ConfigurableJoint");
                    log.Append(" limit=").Append(F(linear.limit));
                    log.Append(" spring=").Append(F(linear.spring));
                    log.Append(" bounce=").Append(F(linear.bounciness));
                    log.Append(" motion=").Append(((int)configurable.xMotion).ToString(CultureInfo.InvariantCulture));
                    log.Append(',').Append(((int)configurable.yMotion).ToString(CultureInfo.InvariantCulture));
                    log.Append(',').Append(((int)configurable.zMotion).ToString(CultureInfo.InvariantCulture));
                    log.Append(" angular=").Append(((int)configurable.angularXMotion).ToString(CultureInfo.InvariantCulture));
                    log.Append(',').Append(((int)configurable.angularYMotion).ToString(CultureInfo.InvariantCulture));
                    log.Append(',').Append(((int)configurable.angularZMotion).ToString(CultureInfo.InvariantCulture));
                    log.Append(" axis=").Append(F(configurable.axis.x)).Append(',').Append(F(configurable.axis.y)).Append(',').Append(F(configurable.axis.z));
                    log.Append(" secondary=").Append(F(configurable.secondaryAxis.x)).Append(',').Append(F(configurable.secondaryAxis.y)).Append(',').Append(F(configurable.secondaryAxis.z));
                    Write(log.ToString());
                }
                b.Append('}');
            }
        }
        b.Append("],");

        Key(b, "contraption"); b.Append('{');
        Key(b, "parts"); b.Append('[');
        for (int i = 0; i < parts.Count; i++)
        {
            if (i > 0) b.Append(',');
            Str(b, "p" + i.ToString(CultureInfo.InvariantCulture));
        }
        b.Append("],");
        Key(b, "connections"); b.Append('[');
        List<string> connections = new List<string>();
        for (int i = 0; i < parts.Count; i++)
        {
            Component part = parts[i] as Component;
            if (part == null) continue;
            Component[] joints = part.GetComponents(typeof(Joint));
            for (int j = 0; j < joints.Length; j++)
            {
                Joint joint = joints[j] as Joint;
                if (joint == null || joint.connectedBody == null || !bodyIds.ContainsKey(joint.connectedBody)) continue;
                string a = "p" + i.ToString(CultureInfo.InvariantCulture);
                string other = bodyIds[joint.connectedBody];
                string pair = string.CompareOrdinal(a, other) < 0 ? a + "|" + other : other + "|" + a;
                if (!connections.Contains(pair)) connections.Add(pair);
            }
        }
        connections.Sort(StringComparer.Ordinal);
        for (int i = 0; i < connections.Count; i++)
        {
            if (i > 0) b.Append(',');
            string[] ab = connections[i].Split('|');
            b.Append('[');
            Str(b, ab[0]); b.Append(',');
            Str(b, ab[1]);
            b.Append(']');
        }
        b.Append("]},");
        b.Append("\"events\":[],\"trace\":[]}");

        string fileName = dumpCount > 1 ? "canonical2.json" : "canonical.json";
        string path = Path.Combine(Path.GetDirectoryName(Application.dataPath), fileName);
        File.WriteAllText(path, b.ToString(), new UTF8Encoding(false));
        Write("DUMP wrote " + path + " bytes=" + b.Length.ToString(CultureInfo.InvariantCulture));
        if (traceTicks > 0 && dumpCount == 1)
        {
            IList traceSource = Get(contraption, "Parts") as IList;
            traceParts = new Component[traceSource == null ? 0 : traceSource.Count];
            for (int i = 0; i < traceParts.Length; i++)
            {
                traceParts[i] = traceSource[i] as Component;
            }
            traceActive = true;
            traceSamples = 0;
            driveApplied = false;
            impulseApplied = false;
            ropeImpulseApplied = false;
            traceContraption = contraption;
            lastFixedTime = -1f;
            ApplyTimePolicy();
            LogPowerParts(contraption);
            traceStartTime = Time.fixedTime;
            traceBuffer = new StringBuilder(1 << 16);
            traceBuffer.Append("{\"meta\":{\"unity\":");
            Str(traceBuffer, Application.unityVersion);
            traceBuffer.Append(",\"seed\":").Append(seed.ToString(CultureInfo.InvariantCulture));
            traceBuffer.Append(",\"ticks\":").Append(traceTicks.ToString(CultureInfo.InvariantCulture));
            traceBuffer.Append(",\"capture\":").Append(Time.captureFramerate);
            traceBuffer.Append(",\"target\":").Append(Application.targetFrameRate);
            traceBuffer.Append(",\"fixed_dt\":").Append(F(Time.fixedDeltaTime));
            traceBuffer.Append(",\"drive\":").Append(driveStep);
            traceBuffer.Append(",\"impulse\":").Append(impulseStep);
            traceBuffer.Append(",\"isolate\":").Append(isolate ? 1 : 0);
            traceBuffer.Append(",\"touch\":").Append(touchParts.Length);
            traceBuffer.Append("},\"samples\":[");
        }
        if (traceTicks > 0 && dumpCount > 1)
        {
            IList rebuilt = Get(contraption, "Parts") as IList;
            traceParts = new Component[rebuilt == null ? 0 : rebuilt.Count];
            for (int i = 0; i < traceParts.Length; i++)
            {
                traceParts[i] = rebuilt[i] as Component;
            }
            traceContraption = contraption;
            Write("TRACE rebound parts=" + traceParts.Length);
        }
    }

    static void ApplyRopeImpulse()
    {
        try
        {
            IList ropes = traceContraption == null ? null : Get(traceContraption, "m_ropes") as IList;
            if (ropes == null || ropeImpulseRope < 0 || ropeImpulseRope >= ropes.Count)
            {
                Write("DRIVE rope_impulse bad rope");
                return;
            }
            List<Rigidbody> segments = RopeSegments(ropes[ropeImpulseRope]);
            if (ropeImpulseSegment < 0 || ropeImpulseSegment >= segments.Count)
            {
                Write("DRIVE rope_impulse bad seg");
                return;
            }
            segments[ropeImpulseSegment].AddForce(ropeImpulse, ForceMode.Impulse);
            Write("DRIVE rope_impulse r=" + ropeImpulseRope + " seg=" + ropeImpulseSegment
                + " f=" + F(ropeImpulse.x) + "," + F(ropeImpulse.y) + "," + F(ropeImpulse.z));
        }
        catch (Exception error)
        {
            Write("DRIVE rope_impulse ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static void ApplyImpulse()
    {
        try
        {
            if (traceParts == null || impulseBody < 0 || impulseBody >= traceParts.Length)
            {
                Write("DRIVE impulse bad body");
                return;
            }
            Component part = traceParts[impulseBody];
            Rigidbody body = part == null ? null : part.rigidbody;
            if (body == null)
            {
                Write("DRIVE impulse no rigidbody");
                return;
            }
            body.AddForce(impulse, ForceMode.Impulse);
            Write("DRIVE impulse body=" + impulseBody + " f=" + F(impulse.x) + "," + F(impulse.y) + "," + F(impulse.z));
        }
        catch (Exception error)
        {
            Write("DRIVE impulse ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static void LogMass(string tag)
    {
        try
        {
            float total = 0f;
            int alive = 0;
            if (traceParts != null)
            {
                for (int i = 0; i < traceParts.Length; i++)
                {
                    Component part = traceParts[i];
                    Rigidbody body = part == null ? null : part.rigidbody;
                    if (body == null)
                    {
                        continue;
                    }
                    total += body.mass;
                    alive++;
                }
            }
            Write("MASS " + tag + " parts=" + alive + " mass=" + F(total));
        }
        catch (Exception error)
        {
            Write("MASS ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static void DoReload()
    {
        try
        {
            Type manager = GameType("GameManager");
            object instance = manager == null ? null : Static(manager, "Instance", "m_instance");
            MethodInfo reload = manager == null ? null : manager.GetMethod(
                "ReloadCurrentLevel", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic);
            if (instance == null || reload == null)
            {
                Write("RELOAD missing GameManager.ReloadCurrentLevel");
                return;
            }
            LogMass("reload-before");
            ParameterInfo[] parameters = reload.GetParameters();
            object[] args = parameters.Length == 1 && parameters[0].ParameterType == typeof(bool)
                ? new object[] { true }
                : new object[parameters.Length];
            reload.Invoke(instance, args);
            if (loadIndex >= 0)
            {
                levelStarted = false;
            }
            Write("RELOAD invoked");
        }
        catch (Exception error)
        {
            Write("RELOAD ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static void DoStop()
    {
        LogMass("stop-before");
        InvokeContraption("StopContraption");
        stopAfterAt = traceSamples + 1;
    }

    static void InvokeTouch(Component part)
    {
        try
        {
            if (part == null)
            {
                Write("DRIVE touch null part");
                return;
            }
            MethodInfo method = part.GetType().GetMethod(
                "OnTouch", BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic, null, Type.EmptyTypes, null);
            if (method == null)
            {
                Write("DRIVE no OnTouch on " + part.GetType().Name);
                return;
            }
            method.Invoke(part, null);
            Write("DRIVE touch " + part.GetType().Name + " " + part.name);
        }
        catch (Exception error)
        {
            Write("DRIVE touch ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static void InvokeContraption(string methodName)
    {
        try
        {
            Type type = GameType("Contraption");
            MethodInfo method = type == null ? null : type.GetMethod(methodName, BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic, null, Type.EmptyTypes, null);
            if (method == null)
            {
                Write("DRIVE no " + methodName);
                return;
            }
            if (traceContraption == null)
            {
                Write("DRIVE no contraption");
                return;
            }
            method.Invoke(traceContraption, null);
            Write("DRIVE " + methodName);
        }
        catch (Exception error)
        {
            Write("DRIVE " + methodName + " ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    static void RecordTrace()
    {
        try
        {
            float fixedTime = Time.fixedTime;
            if (fixedTime == lastFixedTime)
            {
                return;
            }
            lastFixedTime = fixedTime;
            float relative = fixedTime - traceStartTime;
            if (traceSamples > 0)
            {
                traceBuffer.Append(',');
            }
            traceSamples++;
            traceBuffer.Append('{');
            Key(traceBuffer, "t"); traceBuffer.Append(F(relative)); traceBuffer.Append(',');
            Key(traceBuffer, "frame"); traceBuffer.Append(Time.frameCount.ToString(CultureInfo.InvariantCulture)); traceBuffer.Append(',');
            Key(traceBuffer, "bodies"); traceBuffer.Append('[');
            for (int i = 0; i < traceParts.Length; i++)
            {
                if (i > 0) traceBuffer.Append(',');
                Component part = traceParts[i];
                traceBuffer.Append('{');
                Key(traceBuffer, "id"); Str(traceBuffer, "p" + i.ToString(CultureInfo.InvariantCulture)); traceBuffer.Append(',');
                Key(traceBuffer, "alive"); traceBuffer.Append(part == null ? "false" : "true");
                Rigidbody body = part == null ? null : part.rigidbody;
                if (body != null)
                {
                    traceBuffer.Append(',');
                    Key(traceBuffer, "pos"); Vec(traceBuffer, body.position); traceBuffer.Append(',');
                    Key(traceBuffer, "rot"); Quat(traceBuffer, body.rotation); traceBuffer.Append(',');
                    Key(traceBuffer, "vel"); Vec(traceBuffer, body.velocity); traceBuffer.Append(',');
                    Key(traceBuffer, "ang"); Vec(traceBuffer, body.angularVelocity);
                }
                traceBuffer.Append('}');
            }
            traceBuffer.Append("]}");
            if (driveStep > 0 && !driveApplied && traceSamples >= driveStep)
            {
                driveApplied = true;
                Write("DRIVE activate at sample=" + traceSamples + " t=" + F(relative));
                InvokeContraption("ActivateAllPoweredParts");
                if (touchAll && traceParts != null)
                {
                    for (int t = 0; t < traceParts.Length; t++)
                    {
                        InvokeTouch(traceParts[t]);
                    }
                }
                for (int t = 0; t < touchParts.Length; t++)
                {
                    int index = touchParts[t];
                    if (traceParts == null || index < 0 || index >= traceParts.Length)
                    {
                        Write("DRIVE touch bad body " + index);
                        continue;
                    }
                    InvokeTouch(traceParts[index]);
                }
                LogPowerParts(traceContraption);
            }
            if (touch2Step > 0 && !touch2Applied && traceSamples >= touch2Step)
            {
                touch2Applied = true;
                if (traceParts != null)
                {
                    if (touch2All)
                    {
                        for (int t = 0; t < traceParts.Length; t++)
                        {
                            InvokeTouch(traceParts[t]);
                        }
                    }
                    for (int t = 0; t < touch2Parts.Length; t++)
                    {
                        int index = touch2Parts[t];
                        if (index < 0 || index >= traceParts.Length)
                        {
                            Write("DRIVE touch2 bad body " + index);
                            continue;
                        }
                        InvokeTouch(traceParts[index]);
                    }
                }
            }
            if (impulseStep > 0 && !impulseApplied && traceSamples >= impulseStep)
            {
                impulseApplied = true;
                ApplyImpulse();
            }
            if (ropeImpulseStep > 0 && !ropeImpulseApplied && traceSamples >= ropeImpulseStep)
            {
                ropeImpulseApplied = true;
                ApplyRopeImpulse();
            }
            if (reloadStep > 0 && !reloadApplied && traceSamples >= reloadStep)
            {
                reloadApplied = true;
                DoReload();
            }
            if (stopStep > 0 && !stopApplied && traceSamples >= stopStep)
            {
                stopApplied = true;
                DoStop();
            }
            if (stopAfterAt > 0 && traceSamples >= stopAfterAt)
            {
                stopAfterAt = -1;
                LogMass("stop-after");
            }
            if (traceSamples >= traceTicks)
            {
                traceActive = false;
                traceBuffer.Append("]}");
                string path = Path.Combine(Path.GetDirectoryName(Application.dataPath), "trace.json");
                File.WriteAllText(path, traceBuffer.ToString(), new UTF8Encoding(false));
                Write("TRACE wrote " + path + " samples=" + traceSamples.ToString(CultureInfo.InvariantCulture));
            }
        }
        catch (Exception error)
        {
            traceActive = false;
            Write("TRACE ERR " + error.GetType().Name + " " + error.Message);
        }
    }

    public static void Tick(object contraption)
    {
        try
        {
            if (isolate && traceContraption != null)
            {
                Component self = contraption as Component;
                Component keep = traceContraption as Component;
                if (self != null && keep != null && !SameObject(self, keep))
                {
                    DestroyOtherContraptions(keep);
                    return;
                }
            }
            if (controllerPrefab == null)
            {
                Type managerType = GameType("MenuContraptionManager");
                UnityEngine.Object manager = managerType == null ? null : UnityEngine.Object.FindObjectOfType(managerType);
                if (manager != null)
                {
                    controllerPrefab = Get(manager, "m_menuContraptionControllerPrefab") as UnityEngine.Object;
                    if (controllerPrefab != null)
                    {
                        Write("LEVEL captured controller prefab");
                    }
                }
            }
            if (datasetName != null && !datasetStarted)
            {
                if (!datasetFailed && controllerPrefab != null && Time.frameCount >= waitFrame)
                {
                    if (isolate)
                    {
                        DestroyOtherContraptions(null);
                    }
                    StartDatasetContraption();
                }
                return;
            }
            if (loadIndex >= 0 && !loadStarted)
            {
                loadStarted = true;
                Write("LOAD levelCount=" + Application.levelCount + " current=" + Application.loadedLevel + " " + Application.loadedLevelName);
                Write("LOAD Application.LoadLevel(" + loadIndex + ")");
                try
                {
                    Application.LoadLevel(loadIndex);
                    Write("LOAD done scene=" + Application.loadedLevel + " " + Application.loadedLevelName);
                }
                catch (Exception error)
                {
                    Write("LOAD ERR " + error.GetType().Name + " " + error.Message);
                }
                return;
            }
            if (loadIndex >= 0 && frames % 60 == 0)
            {
                Write("SCENE " + Application.loadedLevel + " " + Application.loadedLevelName + " levelCount=" + Application.levelCount);
            }
            if (loadIndex >= 0 && loadStarted && !levelStarted && Application.loadedLevel == loadIndex)
            {
                levelStarted = true;
                StartLevelContraption();
            }
            if (traceActive)
            {
                RecordTrace();
            }
            Component ropeOwner = contraption as Component;
            Component keepOwner = traceContraption as Component;
            if (keepOwner == null || ropeOwner == null || SameObject(ropeOwner, keepOwner))
            {
                if (Time.fixedTime != ropeFixedTime)
                {
                    ropeFixedTime = Time.fixedTime;
                    LogRopes(contraption);
                }
            }
            frames++;
            if (frames % Every != 0)
            {
                return;
            }
            IList parts = Get(contraption, "Parts") as IList;
            if (parts == null)
            {
                return;
            }
            string[] names = Snapshot(contraption);
            if (names.Length != lastNames.Length)
            {
                Write("PARTS " + lastNames.Length + "->" + names.Length);
                lastNames = names;
            }
            object running = Get(contraption, "isRunning");
            Write("F " + contraption.GetHashCode() + " " + Time.frameCount + " " + Number(Time.time) + " " + parts.Count + " " + (running is bool && (bool)running ? 1 : 0));
            for (int i = 0; i < parts.Count; i++)
            {
                Component part = parts[i] as Component;
                if (part == null)
                {
                    Write("P - null");
                    continue;
                }
                object kind = Get(part, "m_partType");
                Rigidbody body = part.rigidbody;
                StringBuilder line = new StringBuilder();
                line.Append("P ").Append(part.name).Append(' ').Append(part.GetType().Name);
                line.Append(' ').Append(kind == null ? "?" : kind.ToString());
                if (body == null)
                {
                    line.Append(" norigidbody");
                }
                else
                {
                    line.Append(" drag=").Append(Number(body.drag));
                    line.Append(" m=").Append(Number(body.mass));
                    line.Append(" y=").Append(Number(body.position.y));
                    line.Append(" vy=").Append(Number(body.velocity.y));
                    line.Append(" vx=").Append(Number(body.velocity.x));
                    line.Append(" kin=").Append(body.isKinematic ? 1 : 0);
                }
                Write(line.ToString());
            }
        }
        catch (Exception error)
        {
            Write("ERR " + error.GetType().Name + " " + error.Message);
        }
    }
}