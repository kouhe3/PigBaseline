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

        // Capture the force vector that the game hands to PhysX (the argument of
        // Rigidbody::AddForceAtPosition), so the per-step force law can be checked at runtime.
        // FanPropeller has a rotor recoil branch first, so it takes the last call site.
        private static readonly (string Type, string Method, string Hook, bool Last)[] ForceHooks =
        [
            ("MotorWheel", "FixedUpdate", "Force", false),
            ("Bellows", "FixedUpdate", "Force", false),
            ("Rocket", "FixedUpdate", "Force", false),
            ("FanPropeller", "FixedUpdate", "Force", true),
            ("Rope", "PullEndpoints", "Force", false),
        ];

        // Per-segment forces in Rope::FixedUpdate are plain AddForce calls; log the receiver,
        // the vector and the call-site ordinal (drag / attraction / repulsion).
        private static readonly (string Type, string Method, string Hook)[] BodyForceHooks =
        [
            ("Rope", "FixedUpdate", "RopeForce"),
            ("Balloon", "FixedUpdate", "BalloonForce"),
            ("Sandbag", "Drop", "SandbagDrop"),
        ];

        // TNT::AddExplosionForce(target, forceFactor) hands each hit collider's share to
        // Rigidbody::AddForce; the share is the second method argument (ldarg.2), so pass it
        // to the hook along with the vector and the target body.
        private static readonly (string Type, string Method, string Hook)[] FactorForceHooks =
        [
            ("TNT", "AddExplosionForce", "TntForce"),
            ("TNTBox", "AddExplosionForce", "TntForce"),
        ];

        // Generic all-sites hooks for force sources without a dedicated hook: every
        // AddForce / AddForceAtPosition call in the method is wrapped and logged with its
        // IL-order site ordinal. The call arguments are spilled to locals and restored, so
        // the insertion does not depend on an op_Multiply pattern.
        private static readonly (string Type, string Method, string AddHook, string AtHook)[] SiteForceHooks =
        [
            ("Umbrella", "FixedUpdate", "ForceSite", "ForceSiteAt"),
            ("PoweredUmbrella", "FixedUpdate", "ForceSite", "ForceSiteAt"),
            ("Tail", "FixedUpdate", "ForceSite", "ForceSiteAt"),
            ("Wings", "FixedUpdate", "ForceSite", "ForceSiteAt"),
            ("Frame", "FixedUpdate", "ForceSite", "ForceSiteAt"),
            ("WindArea", "FixedUpdate", "ForceSite", "ForceSiteAt"),
        ];

        // Entry snapshots taken before the method clears the inherited WindVelocity.
        private static readonly (string Type, string Method, string Hook)[] WindSnapshotHooks =
        [
            ("Tail", "FixedUpdate", "WindInput"),
            ("Wings", "FixedUpdate", "WindInput"),
            ("Umbrella", "FixedUpdate", "WindInput"),
            ("PoweredUmbrella", "FixedUpdate", "WindInput"),
        ];

        // Methods whose float return value feeds a force law (MotorWheel::SpeedInDirection).
        private static readonly (string Type, string Method, string Hook)[] ReturnFloatHooks =
        [
            ("MotorWheel", "SpeedInDirection", "MotorSpeed"),
        ];

        private static readonly (string Name, string Type, string Method, float From, float To, bool Pow)[] Mutants =
        [
            ("thrust-exponent", "MotorWheel", "FixedUpdate", 0.4f, 0.45f, true),
            ("speed-exponent", "MotorWheel", "FixedUpdate", 0.5f, 0.6f, true),
            ("bellows-window", "Bellows", "FixedUpdate", 0.5f, 0.45f, false),
            ("body-drag", "BasePart", "EnsureRigidbody", 0.2f, 0.25f, false),
            ("fan-left-exponent", "FanPropeller", "FixedUpdate", 1.5f, 1.2f, true),
            ("fan-rotor-blend", "FanPropeller", "FixedUpdate", 0.5f, 0.6f, false),
            ("tnt-exponent", "TNT", "AddExplosionForce", 1.5f, 1.25f, true),
            ("umbrella-drag", "Umbrella", "FixedUpdate", 0.5f, 0.6f, false),
            ("wings-lift-curve", "Wings", "Start", 1.5f, 1.2f, false),
            ("tail-angle-offset", "Tail", "FixedUpdate", 30f, 35f, false),
        ];

        private static int Main(string[] args)
        {
            if (args.Length == 3 && args[0] == "mutate")
            {
                return Mutate(args[1], args[2]);
            }
            if (args.Length != 2)
            {
                Console.Error.WriteLine("usage: pigpatch <Assembly-CSharp.dll> <PigProbe.dll>");
                Console.Error.WriteLine("       pigpatch mutate <Assembly-CSharp.dll> <thrust-exponent|speed-exponent>");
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

            foreach ((string typeName, string methodName, string hookName, bool last) in ForceHooks)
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
                    Console.WriteLine($"skip {typeName}::{methodName} force call (already hooked)");
                    continue;
                }
                InsertForceHook(method, Import(hookName), last);
                Console.WriteLine($"patched {typeName}::{methodName} force call -> PigProbe.{hookName}");
                patched++;
            }

            foreach ((string typeName, string methodName, string hookName) in ReturnFloatHooks)
            {
                TypeDefinition type = FindType(module, typeName);
                MethodDefinition method = type == null ? null : FindSingleParameter(type, methodName);
                if (method == null || !method.HasBody)
                {
                    Console.WriteLine($"skip {typeName}::{methodName} (not in this build)");
                    continue;
                }
                if (AlreadyHooked(method, hookName))
                {
                    Console.WriteLine($"skip {typeName}::{methodName} return (already hooked)");
                    continue;
                }
                InsertReturnFloatHook(method, Import(hookName));
                Console.WriteLine($"patched {typeName}::{methodName} return -> PigProbe.{hookName}");
                patched++;
            }

            foreach ((string typeName, string methodName, string hookName) in BodyForceHooks)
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
                    Console.WriteLine($"skip {typeName}::{methodName} body force calls (already hooked)");
                    continue;
                }
                InsertBodyForceHook(method, Import(hookName));
                Console.WriteLine($"patched {typeName}::{methodName} body force calls -> PigProbe.{hookName}");
                patched++;
            }

            foreach ((string typeName, string methodName, string hookName) in FactorForceHooks)
            {
                TypeDefinition type = FindType(module, typeName);
                MethodDefinition method = type == null ? null : FindMethodWithParameters(type, methodName, 2);
                if (method == null || !method.HasBody)
                {
                    Console.WriteLine($"skip {typeName}::{methodName} (not in this build)");
                    continue;
                }
                if (AlreadyHooked(method, hookName))
                {
                    Console.WriteLine($"skip {typeName}::{methodName} factor force call (already hooked)");
                    continue;
                }
                InsertFactorForceHook(method, Import(hookName));
                Console.WriteLine($"patched {typeName}::{methodName} factor force call -> PigProbe.{hookName}");
                patched++;
            }

            foreach ((string typeName, string methodName, string addName, string atName) in SiteForceHooks)
            {
                TypeDefinition type = FindType(module, typeName);
                MethodDefinition method = type == null ? null : FindMethod(type, methodName);
                if (method == null || !method.HasBody)
                {
                    Console.WriteLine($"skip {typeName}::{methodName} (not in this build)");
                    continue;
                }
                if (AlreadyHooked(method, addName) || AlreadyHooked(method, atName))
                {
                    Console.WriteLine($"skip {typeName}::{methodName} force sites (already hooked)");
                    continue;
                }
                int sites = InsertSiteForceHooks(method, Import(addName), Import(atName));
                Console.WriteLine($"patched {typeName}::{methodName} force sites={sites} -> PigProbe.{addName}/{atName}");
                patched++;
            }

            foreach ((string typeName, string methodName, string hookName) in WindSnapshotHooks)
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
                    Console.WriteLine($"skip {typeName}::{methodName} wind snapshot (already hooked)");
                    continue;
                }
                InsertHook(method, Import(hookName));
                Console.WriteLine($"patched {typeName}::{methodName} wind snapshot -> PigProbe.{hookName}");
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

        private static void InsertForceHook(MethodDefinition method, MethodReference hook, bool last)
        {
            ILProcessor il = method.Body.GetILProcessor();
            List<Instruction> calls = [];
            foreach (Instruction instruction in method.Body.Instructions)
            {
                if (instruction.OpCode == OpCodes.Callvirt
                    && instruction.Operand is MethodReference target
                    && target.Name == "AddForceAtPosition")
                {
                    calls.Add(instruction);
                }
            }
            if (calls.Count == 0)
            {
                throw new InvalidOperationException("no AddForceAtPosition in " + method.FullName);
            }
            Instruction call = last ? calls[^1] : calls[0];
            Instruction multiply = null;
            for (Instruction cursor = call.Previous; cursor != null; cursor = cursor.Previous)
            {
                if (cursor.OpCode == OpCodes.Call
                    && cursor.Operand is MethodReference source
                    && source.Name == "op_Multiply"
                    && source.ReturnType.Name == "Vector3")
                {
                    multiply = cursor;
                    break;
                }
            }
            if (multiply == null)
            {
                throw new InvalidOperationException("no Vector3 op_Multiply before AddForceAtPosition in " + method.FullName);
            }
            VariableDefinition temp = new VariableDefinition(((MethodReference)multiply.Operand).ReturnType);
            method.Body.Variables.Add(temp);
            method.Body.MaxStackSize = Math.Max(method.Body.MaxStackSize + 2, 8);
            Instruction[] sequence =
            [
                il.Create(OpCodes.Stloc, temp),
                il.Create(OpCodes.Ldarg_0),
                il.Create(OpCodes.Ldloc, temp),
                il.Create(OpCodes.Call, hook),
                il.Create(OpCodes.Ldloc, temp),
            ];
            Instruction after = multiply;
            foreach (Instruction instruction in sequence)
            {
                il.InsertAfter(after, instruction);
                after = instruction;
            }
        }

        private static void InsertReturnFloatHook(MethodDefinition method, MethodReference hook)
        {
            ILProcessor il = method.Body.GetILProcessor();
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
            foreach (Instruction ret in returns)
            {
                VariableDefinition temp = new VariableDefinition(method.Module.TypeSystem.Single);
                method.Body.Variables.Add(temp);
                method.Body.MaxStackSize = Math.Max(method.Body.MaxStackSize + 2, 6);
                Instruction[] sequence =
                [
                    il.Create(OpCodes.Stloc, temp),
                    il.Create(OpCodes.Ldarg_0),
                    il.Create(OpCodes.Ldloc, temp),
                    il.Create(OpCodes.Call, hook),
                    il.Create(OpCodes.Ldloc, temp),
                ];
                Instruction first = sequence[0];
                foreach (Instruction instruction in sequence)
                {
                    il.InsertBefore(ret, instruction);
                }
                foreach (Instruction instruction in method.Body.Instructions)
                {
                    if (instruction.Operand == ret)
                    {
                        instruction.Operand = first;
                    }
                    else if (instruction.Operand is Instruction[] targets)
                    {
                        for (int i = 0; i < targets.Length; i++)
                        {
                            if (targets[i] == ret)
                            {
                                targets[i] = first;
                            }
                        }
                    }
                }
            }
        }

        private static void InsertBodyForceHook(MethodDefinition method, MethodReference hook)
        {
            ILProcessor il = method.Body.GetILProcessor();
            List<Instruction> calls = [];
            foreach (Instruction instruction in method.Body.Instructions)
            {
                if (instruction.OpCode == OpCodes.Callvirt
                    && instruction.Operand is MethodReference target
                    && target.Name == "AddForce")
                {
                    calls.Add(instruction);
                }
            }
            if (calls.Count == 0)
            {
                throw new InvalidOperationException("no AddForce in " + method.FullName);
            }
            int site = 0;
            foreach (Instruction call in calls)
            {
                MethodReference addForce = (MethodReference)call.Operand;
                Instruction multiply = null;
                for (Instruction cursor = call.Previous; cursor != null; cursor = cursor.Previous)
                {
                    if (cursor.OpCode == OpCodes.Call
                        && cursor.Operand is MethodReference source
                        && source.Name == "op_Multiply"
                        && source.ReturnType.Name == "Vector3")
                    {
                        multiply = cursor;
                        break;
                    }
                }
                if (multiply == null)
                {
                    throw new InvalidOperationException("no Vector3 op_Multiply before AddForce in " + method.FullName);
                }
                VariableDefinition force = new VariableDefinition(((MethodReference)multiply.Operand).ReturnType);
                VariableDefinition body = new VariableDefinition(addForce.DeclaringType);
                method.Body.Variables.Add(force);
                method.Body.Variables.Add(body);
                method.Body.MaxStackSize = Math.Max(method.Body.MaxStackSize + 4, 10);
                Instruction[] sequence =
                [
                    il.Create(OpCodes.Stloc, force),
                    il.Create(OpCodes.Stloc, body),
                    il.Create(OpCodes.Ldarg_0),
                    il.Create(OpCodes.Ldloc, body),
                    il.Create(OpCodes.Ldloc, force),
                    il.Create(OpCodes.Ldc_I4, site),
                    il.Create(OpCodes.Call, hook),
                    il.Create(OpCodes.Ldloc, body),
                    il.Create(OpCodes.Ldloc, force),
                ];
                Instruction after = multiply;
                foreach (Instruction instruction in sequence)
                {
                    il.InsertAfter(after, instruction);
                    after = instruction;
                }
                site++;
            }
        }

        private static void InsertFactorForceHook(MethodDefinition method, MethodReference hook)
        {
            ILProcessor il = method.Body.GetILProcessor();
            Instruction call = null;
            foreach (Instruction instruction in method.Body.Instructions)
            {
                if (instruction.OpCode == OpCodes.Callvirt
                    && instruction.Operand is MethodReference target
                    && target.Name == "AddForce")
                {
                    call = instruction;
                    break;
                }
            }
            if (call == null)
            {
                throw new InvalidOperationException("no AddForce in " + method.FullName);
            }
            MethodReference addForce = (MethodReference)call.Operand;
            Instruction multiply = null;
            for (Instruction cursor = call.Previous; cursor != null; cursor = cursor.Previous)
            {
                if (cursor.OpCode == OpCodes.Call
                    && cursor.Operand is MethodReference source
                    && source.Name == "op_Multiply"
                    && source.ReturnType.Name == "Vector3")
                {
                    multiply = cursor;
                    break;
                }
            }
            if (multiply == null)
            {
                throw new InvalidOperationException("no Vector3 op_Multiply before AddForce in " + method.FullName);
            }
            VariableDefinition force = new VariableDefinition(((MethodReference)multiply.Operand).ReturnType);
            VariableDefinition body = new VariableDefinition(addForce.DeclaringType);
            method.Body.Variables.Add(force);
            method.Body.Variables.Add(body);
            method.Body.MaxStackSize = Math.Max(method.Body.MaxStackSize + 4, 10);
            Instruction[] sequence =
            [
                il.Create(OpCodes.Stloc, force),
                il.Create(OpCodes.Stloc, body),
                il.Create(OpCodes.Ldarg_0),
                il.Create(OpCodes.Ldarg_2),
                il.Create(OpCodes.Ldloc, body),
                il.Create(OpCodes.Ldloc, force),
                il.Create(OpCodes.Call, hook),
                il.Create(OpCodes.Ldloc, body),
                il.Create(OpCodes.Ldloc, force),
            ];
            Instruction after = multiply;
            foreach (Instruction instruction in sequence)
            {
                il.InsertAfter(after, instruction);
                after = instruction;
            }
        }

        private static int InsertSiteForceHooks(MethodDefinition method, MethodReference addHook, MethodReference atHook)
        {
            ILProcessor il = method.Body.GetILProcessor();
            List<Instruction> calls = [];
            foreach (Instruction instruction in method.Body.Instructions)
            {
                if (instruction.OpCode == OpCodes.Callvirt
                    && instruction.Operand is MethodReference target
                    && target.DeclaringType != null
                    && target.DeclaringType.Name == "Rigidbody"
                    && (target.Name == "AddForce" || target.Name == "AddForceAtPosition"))
                {
                    calls.Add(instruction);
                }
            }
            if (calls.Count == 0)
            {
                throw new InvalidOperationException("no force call in " + method.FullName);
            }
            int site = 0;
            foreach (Instruction call in calls)
            {
                MethodReference target = (MethodReference)call.Operand;
                bool atPosition = target.Name == "AddForceAtPosition";
                int modeIndex = -1;
                if (atPosition && target.Parameters.Count == 3)
                {
                    modeIndex = 2;
                }
                else if (!atPosition && target.Parameters.Count == 2)
                {
                    modeIndex = 1;
                }
                VariableDefinition body = new VariableDefinition(target.DeclaringType);
                VariableDefinition force = new VariableDefinition(target.Parameters[0].ParameterType);
                VariableDefinition position = atPosition ? new VariableDefinition(target.Parameters[1].ParameterType) : null;
                VariableDefinition mode = modeIndex >= 0 ? new VariableDefinition(target.Parameters[modeIndex].ParameterType) : null;
                method.Body.Variables.Add(body);
                method.Body.Variables.Add(force);
                if (position != null)
                {
                    method.Body.Variables.Add(position);
                }
                if (mode != null)
                {
                    method.Body.Variables.Add(mode);
                }
                method.Body.MaxStackSize = Math.Max(method.Body.MaxStackSize + 6, 14);
                List<Instruction> sequence = [];
                if (mode != null)
                {
                    sequence.Add(il.Create(OpCodes.Stloc, mode));
                }
                if (position != null)
                {
                    sequence.Add(il.Create(OpCodes.Stloc, position));
                }
                sequence.Add(il.Create(OpCodes.Stloc, force));
                sequence.Add(il.Create(OpCodes.Stloc, body));
                sequence.Add(il.Create(OpCodes.Ldarg_0));
                sequence.Add(il.Create(OpCodes.Ldloc, body));
                sequence.Add(il.Create(OpCodes.Ldloc, force));
                if (position != null)
                {
                    sequence.Add(il.Create(OpCodes.Ldloc, position));
                }
                sequence.Add(il.Create(OpCodes.Ldc_I4, site));
                sequence.Add(il.Create(OpCodes.Call, atPosition ? atHook : addHook));
                sequence.Add(il.Create(OpCodes.Ldloc, body));
                sequence.Add(il.Create(OpCodes.Ldloc, force));
                if (position != null)
                {
                    sequence.Add(il.Create(OpCodes.Ldloc, position));
                }
                if (mode != null)
                {
                    sequence.Add(il.Create(OpCodes.Ldloc, mode));
                }
                foreach (Instruction instruction in sequence)
                {
                    il.InsertBefore(call, instruction);
                }
                site++;
            }
            return site;
        }

        private static int Mutate(string assemblyPath, string mutant)
        {
            if (!File.Exists(assemblyPath))
            {
                Console.Error.WriteLine($"missing {assemblyPath}");
                return 2;
            }
            AssemblyDefinition game = AssemblyDefinition.ReadAssembly(assemblyPath, new ReaderParameters { InMemory = true });
            (string Name, string Type, string Method, float From, float To, bool Pow) entry = default;
            bool found = false;
            foreach ((string name, string typeName, string methodName, float from, float to, bool pow) in Mutants)
            {
                if (name == mutant)
                {
                    entry = (name, typeName, methodName, from, to, pow);
                    found = true;
                    break;
                }
            }
            if (!found)
            {
                Console.Error.WriteLine($"unknown mutant {mutant}");
                return 2;
            }
            TypeDefinition type = FindType(game.MainModule, entry.Type);
            MethodDefinition method = type == null ? null : FindMethodByName(type, entry.Method);
            if (method == null)
            {
                Console.Error.WriteLine($"missing {entry.Type}::{entry.Method}");
                return 1;
            }
            return RewriteConstant(game, assemblyPath, method, entry.From, entry.To, entry.Pow, mutant);
        }

        private static int RewriteConstant(
            AssemblyDefinition game, string assemblyPath, MethodDefinition method, float from, float to, bool pow, string mutant)
        {
            int changed = 0;
            foreach (Instruction instruction in method.Body.Instructions)
            {
                if (instruction.OpCode != OpCodes.Ldc_R4 || !(instruction.Operand is float value))
                {
                    continue;
                }
                if (Math.Abs(value - from) > 1e-6f)
                {
                    continue;
                }
                if (pow)
                {
                    Instruction next = instruction.Next;
                    if (next == null || next.OpCode != OpCodes.Call
                        || !(next.Operand is MethodReference target) || target.Name != "Pow")
                    {
                        continue;
                    }
                }
                instruction.Operand = to;
                changed++;
            }
            if (changed == 0)
            {
                Console.Error.WriteLine($"{mutant}: constant {from} not found in {method.FullName}");
                return 1;
            }
            game.Write(assemblyPath);
            Console.WriteLine($"mutated {mutant}: {from} -> {to} ({changed} site(s)) in {method.FullName}");
            return 0;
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

        private static MethodDefinition FindSingleParameter(TypeDefinition type, string name)
        {
            foreach (MethodDefinition method in type.Methods)
            {
                if (method.Name == name && method.HasParameters && method.Parameters.Count == 1)
                {
                    return method;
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

        private static MethodDefinition FindMethodByName(TypeDefinition type, string name)
        {
            foreach (MethodDefinition method in type.Methods)
            {
                if (method.Name == name && method.HasBody)
                {
                    return method;
                }
            }
            return null;
        }

        private static MethodDefinition FindMethodWithParameters(TypeDefinition type, string name, int count)
        {
            foreach (MethodDefinition method in type.Methods)
            {
                if (method.Name == name && method.HasParameters && method.Parameters.Count == count)
                {
                    return method;
                }
            }
            return null;
        }
    }
}