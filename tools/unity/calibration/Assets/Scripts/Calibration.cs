// Calibration runner for Unity 3.5.6 (C# 3.0, no LINQ/lambdas).
// Writes calibration.csv next to the player exe and quits.
// Parameters come from docs/facts.md: fixed step 0.02, solver 6, gravity -9.81,
// bounce 2, sleep 0.01, maxAngular 7; drag test mass 1.1 / drag 10 (F03/F44).
using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Text;
using UnityEngine;

public class Calibration : MonoBehaviour
{
    private StreamWriter log;
    private int phase;
    private float phaseStart;
    private GameObject a;
    private GameObject b;
    private Rigidbody ra;
    private Rigidbody rb2;
    private Joint joint;
    private float maxSeparation;
    private float minSeparation = 999f;
    private float breakForce;

    private static string F(float value)
    {
        return value.ToString("0.000000", CultureInfo.InvariantCulture);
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
        string path = Path.Combine(Path.GetDirectoryName(Application.dataPath), "calibration.csv");
        log = new StreamWriter(path, false);
        log.WriteLine("test,step,time,value");
        log.Flush();
        BeginDrag();
    }

    private void BeginDrag()
    {
        phase = 0;
        phaseStart = Time.time;
        a = GameObject.CreatePrimitive(PrimitiveType.Cube);
        a.transform.position = new Vector3(0f, 200f, 0f);
        ra = a.AddComponent<Rigidbody>();
        ra.mass = 1.1f;
        ra.drag = 10f;
        ra.angularDrag = 10f;
        ra.constraints = RigidbodyConstraints.FreezeRotation;
    }

    private void BeginDragTwo()
    {
        phase = 3;
        phaseStart = Time.time;
        a = GameObject.CreatePrimitive(PrimitiveType.Cube);
        a.transform.position = new Vector3(0f, 200f, 0f);
        ra = a.AddComponent<Rigidbody>();
        ra.mass = 1.1f;
        ra.drag = 2f;
        ra.angularDrag = 10f;
        ra.constraints = RigidbodyConstraints.FreezeRotation;
    }

    private void BeginSpring()
    {
        phase = 1;
        phaseStart = Time.time;
        a = GameObject.CreatePrimitive(PrimitiveType.Cube);
        a.transform.position = new Vector3(0f, 50f, 0f);
        ra = a.AddComponent<Rigidbody>();
        ra.mass = 1.1f;
        ra.drag = 0f;
        ra.constraints = RigidbodyConstraints.FreezeRotation;
        b = GameObject.CreatePrimitive(PrimitiveType.Cube);
        b.transform.position = new Vector3(0f, 52f, 0f);
        rb2 = b.AddComponent<Rigidbody>();
        rb2.mass = 0.3f;
        rb2.isKinematic = true;
        ConfigurableJoint cj = a.AddComponent<ConfigurableJoint>();
        cj.connectedBody = rb2;
        cj.anchor = Vector3.zero;
        cj.xMotion = ConfigurableJointMotion.Locked;
        cj.yMotion = ConfigurableJointMotion.Limited;
        cj.zMotion = ConfigurableJointMotion.Locked;
        cj.angularXMotion = ConfigurableJointMotion.Locked;
        cj.angularYMotion = ConfigurableJointMotion.Locked;
        cj.angularZMotion = ConfigurableJointMotion.Locked;
        SoftJointLimit limit = cj.linearLimit;
        limit.limit = 0f;
        limit.spring = 30f;
        limit.bounciness = 0f;
        cj.linearLimit = limit;
        joint = cj;
        maxSeparation = 0f;
        minSeparation = 999f;
    }

    private void BeginBreak()
    {
        phase = 2;
        phaseStart = Time.time;
        a = GameObject.CreatePrimitive(PrimitiveType.Cube);
        a.transform.position = new Vector3(0f, 40f, 0f);
        ra = a.AddComponent<Rigidbody>();
        ra.mass = 1f;
        ra.constraints = RigidbodyConstraints.FreezeRotation;
        b = GameObject.CreatePrimitive(PrimitiveType.Cube);
        b.transform.position = new Vector3(0f, 43f, 0f);
        rb2 = b.AddComponent<Rigidbody>();
        rb2.mass = 100f;
        rb2.isKinematic = true;
        FixedJoint fj = a.AddComponent<FixedJoint>();
        fj.connectedBody = rb2;
        breakForce = 2.369999885559082f + 2.369999885559082f;
        fj.breakForce = breakForce;
        joint = fj;
    }

    private void FixedUpdate()
    {
        if (log == null)
        {
            return;
        }
        float elapsed = Time.time - phaseStart;
        if (phase == 0 && ra != null)
        {
            log.WriteLine("drag," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(ra.velocity.y));
            log.Flush();
            if (elapsed > 3f)
            {
                log.WriteLine("drag_terminal," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(ra.velocity.y));
                UnityEngine.Object.Destroy(a);
                BeginDragTwo();
            }
        }
        else if (phase == 3 && ra != null)
        {
            log.WriteLine("drag2," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(ra.velocity.y));
            log.Flush();
            if (elapsed > 3f)
            {
                log.WriteLine("drag2_terminal," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(ra.velocity.y));
                UnityEngine.Object.Destroy(a);
                BeginSpring();
            }
        }
        else if (phase == 1 && ra != null)
        {
            float separation = Vector3.Distance(a.transform.position, b.transform.position);
            if (separation > maxSeparation) maxSeparation = separation;
            if (separation < minSeparation) minSeparation = separation;
            log.WriteLine("spring," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(separation));
            log.Flush();
            if (elapsed > 3f)
            {
                log.WriteLine("spring_range," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(minSeparation) + "|" + F(maxSeparation));
                UnityEngine.Object.Destroy(a);
                UnityEngine.Object.Destroy(b);
                BeginBreak();
            }
        }
        else if (phase == 4 && ra != null)
        {
            float force4 = elapsed * 200f;
            ra.AddForce(new Vector3(0f, force4, 0f), ForceMode.Force);
            bool broken4 = joint == null;
            log.WriteLine("break2," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(force4) + "," + (broken4 ? "1" : "0"));
            log.Flush();
            if (broken4)
            {
                log.WriteLine("break2_threshold," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(force4));
                log.Flush();
                Finish();
            }
            else if (elapsed > 8f)
            {
                log.WriteLine("break2_timeout," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(force4));
                log.Flush();
                Finish();
            }
        }
        else if (phase == 2 && ra != null)
        {
            // ramp the applied force until the fixed joint reports a break
            float force = elapsed * 60f;
            ra.AddForce(new Vector3(0f, force, 0f), ForceMode.Force);
            bool broken = joint == null;
            log.WriteLine("break," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(force) + "," + (broken ? "1" : "0"));
            log.Flush();
            if (broken)
            {
                log.WriteLine("break_threshold," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(force));
                log.Flush();
                UnityEngine.Object.Destroy(a);
                UnityEngine.Object.Destroy(b);
                BeginBreakTwo();
            }
            else if (elapsed > 8f)
            {
                log.WriteLine("break_timeout," + Time.frameCount + "," + F(Time.fixedTime) + "," + F(force));
                log.Flush();
                Finish();
            }
        }
    }

    private void BeginBreakTwo()
    {
        phase = 4;
        phaseStart = Time.time;
        a = GameObject.CreatePrimitive(PrimitiveType.Cube);
        a.transform.position = new Vector3(0f, 40f, 0f);
        ra = a.AddComponent<Rigidbody>();
        ra.mass = 1f;
        ra.constraints = RigidbodyConstraints.FreezeRotation;
        b = GameObject.CreatePrimitive(PrimitiveType.Cube);
        b.transform.position = new Vector3(0f, 43f, 0f);
        rb2 = b.AddComponent<Rigidbody>();
        rb2.mass = 100f;
        rb2.isKinematic = true;
        FixedJoint fj = a.AddComponent<FixedJoint>();
        fj.connectedBody = rb2;
        breakForce = 10f;
        fj.breakForce = breakForce;
        joint = fj;
    }

    private void Finish()
    {
        log.Flush();
        log.Close();
        log = null;
        Application.Quit();
    }
}