// Editor entry point for Unity 3.5 batchmode:
//   Unity.exe -batchmode -quit -projectPath <proj> -executeMethod BuildCal.Run -logFile <log>
// Creates the calibration scene, adds it to the build, and builds a Windows player.
using System;
using System.IO;
using UnityEditor;
using UnityEngine;

public static class BuildCal
{
    public static void Run()
    {
        string scenePath = "Assets/Calibration.unity";
        EditorApplication.NewScene();
        GameObject host = new GameObject("Calibration");
        host.AddComponent<Calibration>();
        EditorApplication.SaveScene(scenePath, false);

        PlayerSettings.defaultScreenWidth = 320;
        PlayerSettings.defaultScreenHeight = 240;
        PlayerSettings.defaultIsFullScreen = false;
        PlayerSettings.displayResolutionDialog = ResolutionDialogSetting.Disabled;
        PlayerSettings.runInBackground = true;

        string[] scenes = new string[] { scenePath };
        BuildPipeline.BuildPlayer(scenes, "Build/calibration.exe", BuildTarget.StandaloneWindows, BuildOptions.None);

        string project = Directory.GetCurrentDirectory();
        Debug.Log("calibration build done: " + project + "\\Build\\calibration.exe");
    }
}