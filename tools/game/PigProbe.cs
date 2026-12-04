// Injected logger for the 1.0 build. Compiled against the game's own
// mscorlib/UnityEngine (net 2.0 profile) and called from patched IL:
//   Contraption::Update            -> PigProbe.Tick(object)
//   Contraption::StartContraption  -> PigProbe.Start(object)
//   Contraption::StopContraption   -> PigProbe.Stop(object)
// Writes one file next to BadPiggies.exe. Rovio's types are touched by name
// only through reflection except the always-present UnityEngine ones.
using System;
using System.Collections;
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
                if (line.StartsWith("level="))
                {
                    int.TryParse(line.Substring(6), out driveLevel);
                }
                else if (line.StartsWith("autostart="))
                {
                    driveAutostart = line.Substring(10).Trim() != "0";
                }
            }
            Write("DRIVE config level=" + driveLevel + " autostart=" + driveAutostart);
        }
        catch (Exception error)
        {
            Write("DRIVE config error " + error.Message);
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

    static bool background;
    static bool driverCreated;

    public static void Drive(object gameTime)
    {
        try
        {
            if (!driverCreated)
            {
                driverCreated = true;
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

    public static void Tick(object contraption)
    {
        try
        {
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