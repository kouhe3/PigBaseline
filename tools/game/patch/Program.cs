// Inserts PigProbe hook calls at the top of the lifecycle methods so the game
// logs its own state. Writes only the target assembly; no game code changes.
using System;
using System.Collections.Generic;
using System.IO;
using Mono.Cecil;
using Mono.Cecil.Cil;

namespace PigPatch
{
    internal static class Program
    {
        private static readonly (string Type, string Method, string Hook)[] Hooks =
        {
            ("Contraption", "Update", "Tick"),
            ("Contraption", "StartContraption", "Start"),
            ("Contraption", "StopContraption", "Stop"),
            ("GameTime", "Update", "Drive"),
            ("GuiManager", "Update", "Drive"),
        };

        private static readonly (string Type, string Method, string Hook)[] ExitHooks =
        {
            ("Contraption", "StartContraption", "Dump"),
        };

        // Initialization snapshots: the power factor is computed here, before every
        // component value is final, so log the inputs at the moment each part uses them.
        private static readonly (string Type, string Method, string Hook)[] OptionalHooks =
        {
            ("MotorWheel", "InitializeEngine", "Initialize"),
            ("FanPropeller", "InitializeEngine", "Initialize"),
            ("JetEngine", "InitializeEngine", "Initialize"),
            ("PoweredUmbrella", "InitializeEngine", "Initialize"),
            ("Umbrella", "InitializeEngine", "Initialize"),
            ("Bellows", "InitializeEngine", "Initialize"),
        };

        private static int Main(string[] args)
        {
            if (args.Length != 2)
            {
                Console.Error.WriteLine("usage: pigpatch <Assembly-CSharp.dll> <PigProbe.dll>");
                return 2;
            }
            string gameAssembly = args[0];
            string probeAssembly = args[1];
            if (!File.Exists(probeAssembly))
            {
                Console.Error.WriteLine($"missing {probeAssembly}");
                return 2;
            }

            ReaderParameters inMemory = new ReaderParameters { InMemory = true };
            AssemblyDefinition probe = AssemblyDefinition.ReadAssembly(probeAssembly, inMemory);
            AssemblyNameDefinition probeName = probe.Name;
            ModuleDefinition hookModule = probe.MainModule;
            TypeDefinition hookType = null;
            Dictionary<string, MethodDefinition> hooks = new Dictionary<string, MethodDefinition>();
            foreach (TypeDefinition type in hookModule.Types)
            {
                if (type.Name != "PigProbe")
                {
                    continue;
                }
                hookType = type;
                foreach (MethodDefinition method in type.Methods)
                {
                    hooks[method.Name] = method;
                }
            }
            if (hookType == null)
            {
                Console.Error.WriteLine($"{probeAssembly}: PigProbe type not found");
                return 2;
            }
            foreach ((string _, string _, string hookName) in Hooks)
            {
                if (!hooks.ContainsKey(hookName))
                {
                    Console.Error.WriteLine($"{probeAssembly}: PigProbe.{hookName} missing");
                    return 2;
                }
            }
            foreach ((string _, string _, string hookName) in OptionalHooks)
            {
                if (!hooks.ContainsKey(hookName))
                {
                    Console.Error.WriteLine($"{probeAssembly}: PigProbe.{hookName} missing");
                    return 2;
                }
            }

            AssemblyDefinition game = AssemblyDefinition.ReadAssembly(gameAssembly, inMemory);
            ModuleDefinition module = game.MainModule;
            AssemblyNameReference reference = new AssemblyNameReference(probeName.Name, probeName.Version)
            {
                PublicKeyToken = probeName.PublicKeyToken,
                HashAlgorithm = AssemblyHashAlgorithm.None,
            };
            module.AssemblyReferences.Add(reference);

            MethodReference Import(string name)
            {
                MethodDefinition source = hooks[name];
                MethodReference imported = module.ImportReference(source);
                imported.DeclaringType = new TypeReference(hookType.Namespace, hookType.Name, module, reference);
                return imported;
            }

            int patched = 0;
            foreach ((string typeName, string methodName, string hookName) in Hooks)
            {
                TypeDefinition type = FindType(module, typeName);
                if (type == null)
                {
                    Console.Error.WriteLine($"missing type {typeName}");
                    return 1;
                }
                MethodDefinition method = FindMethod(type, methodName);
                if (method == null || !method.HasBody)
                {
                    Console.Error.WriteLine($"missing method {typeName}::{methodName}");
                    return 1;
                }
                if (AlreadyHooked(method, hookName))
                {
                    Console.WriteLine($"skip {typeName}::{methodName} (already hooked)");
                    continue;
                }
                InsertHook(method, Import(hookName));
                Console.WriteLine($"patched {typeName}::{methodName} -> PigProbe.{hookName}");
                patched++;
            }

            foreach ((string typeName, string methodName, string hookName) in ExitHooks)
            {
                TypeDefinition type = FindType(module, typeName);
                if (type == null)
                {
                    Console.Error.WriteLine($"missing type {typeName}");
                    return 1;
                }
                MethodDefinition method = FindMethod(type, methodName);
                if (method == null || !method.HasBody)
                {
                    Console.Error.WriteLine($"missing method {typeName}::{methodName}");
                    return 1;
                }
                if (AlreadyHooked(method, hookName))
                {
                    Console.WriteLine($"skip {typeName}::{methodName} exit (already hooked)");
                    continue;
                }
                InsertExitHook(method, Import(hookName));
                Console.WriteLine($"patched {typeName}::{methodName} exit -> PigProbe.{hookName}");
                patched++;
            }

            foreach ((string typeName, string methodName, string hookName) in OptionalHooks)
            {
                TypeDefinition type = FindType(module, typeName);
                MethodDefinition method = type == null ? null : FindMethod(type, methodName);
                if (method == null || !method.HasBody)
                {
                    Console.WriteLine($"skip {typeName}::{methodName} (not in this build)");
                    continue;
                }
                if (AlreadyHooked(method, hookName))
                {
                    Console.WriteLine($"skip {typeName}::{methodName} (already hooked)");
                    continue;
                }
                InsertHook(method, Import(hookName));
                Console.WriteLine($"patched {typeName}::{methodName} -> PigProbe.{hookName}");
                patched++;
            }

            string backup = gameAssembly + ".orig";
            if (!File.Exists(backup))
            {
                File.Copy(gameAssembly, backup);
            }
            game.Write(gameAssembly);
            Console.WriteLine($"wrote {gameAssembly} ({patched} method(s))");
            return 0;
        }

        private static void InsertHook(MethodDefinition method, MethodReference hook)
        {
            ILProcessor il = method.Body.GetILProcessor();
            Instruction call = il.Create(OpCodes.Call, hook);
            Instruction load = il.Create(OpCodes.Ldarg_0);
            il.InsertBefore(method.Body.Instructions[0], load);
            il.InsertAfter(load, call);
        }

        private static void InsertExitHook(MethodDefinition method, MethodReference hook)
        {
            List<Instruction> returns = [];
            foreach (Instruction instruction in method.Body.Instructions)
            {
                if (instruction.OpCode == OpCodes.Ret)
                {
                    returns.Add(instruction);
                }
            }
            if (returns.Count == 0)
            {
                throw new InvalidOperationException("no ret in " + method.FullName);
            }
            ILProcessor il = method.Body.GetILProcessor();
            foreach (Instruction ret in returns)
            {
                Instruction load = il.Create(OpCodes.Ldarg_0);
                Instruction call = il.Create(OpCodes.Call, hook);
                il.InsertBefore(ret, load);
                il.InsertBefore(ret, call);
                foreach (Instruction instruction in method.Body.Instructions)
                {
                    if (instruction.Operand == ret)
                    {
                        instruction.Operand = load;
                    }
                    else if (instruction.Operand is Instruction[] targets)
                    {
                        for (int i = 0; i < targets.Length; i++)
                        {
                            if (targets[i] == ret)
                            {
                                targets[i] = load;
                            }
                        }
                    }
                }
            }
        }

        private static bool AlreadyHooked(MethodDefinition method, string hookName)
        {
            foreach (Instruction instruction in method.Body.Instructions)
            {
                if (instruction.OpCode == OpCodes.Call
                    && instruction.Operand is MethodReference target
                    && target.DeclaringType != null
                    && target.DeclaringType.Name == "PigProbe"
                    && target.Name == hookName)
                {
                    return true;
                }
            }
            return false;
        }

        private static TypeDefinition FindType(ModuleDefinition module, string name)
        {
            foreach (TypeDefinition type in module.Types)
            {
                if (type.Name == name)
                {
                    return type;
                }
            }
            return null;
        }

        private static MethodDefinition FindMethod(TypeDefinition type, string name)
        {
            foreach (MethodDefinition method in type.Methods)
            {
                if (method.Name == name && method.HasParameters && method.Parameters.Count == 0)
                {
                    return method;
                }
                if (method.Name == name && !method.HasParameters)
                {
                    return method;
                }
            }
            return null;
        }
    }
}