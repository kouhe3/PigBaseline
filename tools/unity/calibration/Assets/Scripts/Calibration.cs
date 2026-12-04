// Calibration runner for Unity 3.5.6 (C# 3.0).
// Reads calibration.cfg next to the exe (key=value lines), runs one test,
// writes calibration.csv and quits. One test per process keeps state clean.
//
//   test=drag   drag=10   mass=1.1   seconds=3
//   test=spring mass=1.1  anchor=0.3  spring=30  seconds=3
//   test=break  break_force=4.74  ramp=60  seconds=8
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using UnityEngine;

public class Calibration : MonoBehaviour
{
    private Dictionary<string, string> cfg = new Dictionary<string, string>();
    private StreamWriter log;
    private float phaseStart;
    private GameObject a;
    private GameObject b;
    private Rigidbody ra;
    private Rigidbody rb;
    private Joint joint;
    private string test = "drag";
    private float seconds = 3f;

    private static string F(float value)
    {
        return value.ToString("0.000000", CultureInfo.InvariantCulture);
    }

    private float Get(string key, float fallback)
    {
        string raw;
        if (!cfg.TryGetValue(key, out raw))
        {
            return fallback;
        }
        float parsed;
        return float.TryParse(raw, NumberStyles.Float, CultureInfo.InvariantCulture, out parsed) ? parsed : fallback;
    }

    private string Root()
    {
        return Path.GetDirectoryName(Application.dataPath);
    }

    private void LoadConfig()
    {
        string path = Path.Combine(Root(), "calibration.cfg");
        if (!File.Exists(path))
        {
            return;
        }
        string[] lines = File.ReadAllLines(path);
        for (int i = 0; i < lines.Length; i++)
        {
            int split = lines[i].IndexOf('=');
            if (split <= 0)
            {
                continue;
            }
            cfg[lines[i].Substring(0, split).Trim()] = lines[i].Substring(split + 1).Trim();
        }
    }

    private void Awake()
    {
        Time.fixedDeltaTime = 0.02f;
        Time.maximumDeltaTime = 0.05f;
        Physics.solverIterationCount = 6;
        Physics.gravity = new Vector3(0f, -9.81f, 0f);
        Physics.bounceThreshold = 2f;
        Physics.sleepVelocity = 0.01f;
        Physics.sleepAngularVelocity = 0.01f;
        Physics.maxAngularVelocity = 7f;
        Physics.minPenetrationForPenalty = 0.001f;

        LoadConfig();
        string t;
        if (cfg.TryGetValue("test", out t))
        {
            test = t;
        }
        seconds = Get("seconds", 3f);

        log = new StreamWriter(Path.Combine(Root(), "calibration.csv"), false);
        log.WriteLine("test,step,time,value,extra");
        log.WriteLine("config,0,0," + test + ",");
        log.Flush();

        if (test == "drag")
        {
            BeginDrag();
        }
        else if (test == "spring")
        {
            BeginSpring();
        }
        else if (test == "break")
        {
            BeginBreak();
        }
        phaseStart = Time.time;
    }

    private void BeginDrag()
    {
        a = GameObject.CreatePrimitive(PrimitiveType.Cube);
        a.transform.position = new Vector3(0f, 200f, 0f);
        ra = a.AddComponent<Rigidbody>();
        ra.mass = Get("mass", 1.1f);
        ra.drag = Get("drag", 10f);
        ra.angularDrag = 10f;
        ra.constraints = RigidbodyConstraints.FreezeRotation;
    }

    private void BeginSpring()
    {
        float gap = Get("gap", 2f);
        a = GameObject.CreatePrimitive(PrimitiveType.Cube);
        a.transform.position = new Vector3(0f, 50f, 0f);
        ra = a.AddComponent<Rigidbody>();
        ra.mass = Get("mass", 1.1f);
        ra.drag = 0f;
        ra.constraints = RigidbodyConstraints.FreezeRotation;
        b = GameObject.CreatePrimitive(PrimitiveType.Cube);
        b.transform.position = new Vector3(0f, 50f + gap, 0f);
        rb = b.AddComponent<Rigidbody>();
        rb.mass = 0.3f;
        rb.isKinematic = true;

        ConfigurableJoint cj = a.AddComponent<ConfigurableJoint>();
        cj.connectedBody = rb;
        cj.anchor = new Vector3(0f, -Get("anchor", 0.5f), 0f);
        cj.xMotion = ConfigurableJointMotion.Locked;
        cj.yMotion = ConfigurableJointMotion.Limited;
        cj.zMotion = ConfigurableJointMotion.Locked;
        cj.angularXMotion = ConfigurableJointMotion.Locked;
        cj.angularYMotion = ConfigurableJointMotion.Locked;
        cj.angularZMotion = ConfigurableJointMotion.Locked;
        SoftJointLimit limit = cj.linearLimit;
        limit.limit = Get("limit", 0f);
        limit.spring = Get("spring", 30f);
        limit.bounciness = Get("bounciness", 0f);
        cj.linearLimit = limit;
        joint = cj;
    }

    private void BeginBreak()
    {
        a = GameObject.CreatePrimitive(PrimitiveType.Cube);
        a.transform.position = new Vector3(0f, 40f, 0f);
        ra = a.AddComponent<Rigidbody>();
        ra.mass = Get("mass", 1f);
        ra.constraints = RigidbodyConstraints.FreezeRotation;
        b = GameObject.CreatePrimitive(PrimitiveType.Cube);
        b.transform.position = new Vector3(0f, 43f, 0f);
        rb = b.AddComponent<Rigidbody>();
        rb.mass = 100f;
        rb.isKinematic = true;
        FixedJoint fj = a.AddComponent<FixedJoint>();
        fj.connectedBody = rb;
        fj.breakForce = Get("break_force", 4.74f);
        fj.breakTorque = float.PositiveInfinity;
        joint = fj;
    }

    private void FixedUpdate()
    {
        if (log == null)
        {
            return;
        }
        float elapsed = Time.time - phaseStart;
        if (test == "drag" && ra != null)
        {
            log.WriteLine("drag," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(ra.velocity.y) + ",");
            log.Flush();
            if (elapsed > seconds)
            {
                log.WriteLine("drag_terminal," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(ra.velocity.y) + ",");
                Done();
            }
        }
        else if (test == "spring" && ra != null)
        {
            float separation = a.transform.position.y - b.transform.position.y;
            log.WriteLine("spring," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(separation) + "," + (joint == null ? "1" : "0"));
            log.Flush();
            if (elapsed > seconds)
            {
                log.WriteLine("spring_end," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(separation) + ",");
                Done();
            }
        }
        else if (test == "break" && ra != null)
        {
            float applied = Get("ramp", 60f) * elapsed;
            ra.AddForce(new Vector3(0f, applied, 0f), ForceMode.Force);
            bool broken = joint == null;
            log.WriteLine("break," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(applied) + "," + (broken ? "1" : "0"));
            log.Flush();
            if (broken || elapsed > seconds)
            {
                log.WriteLine((broken ? "break_threshold" : "break_timeout") + "," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(applied) + ",");
                Done();
            }
        }
    }

    private void Done()
    {
        log.Flush();
        log.Close();
        log = null;
        Application.Quit();
    }
}