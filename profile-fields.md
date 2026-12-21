# What one JVM run records per method, and which of it is shareable

JDK: `~/Desktop/tools/jdk`, branch `aot-portable-profile` at `519fc94502c` (JDK 25 GA plus the portable
profile). Paths are under `src/hotspot/`. Every row is a field that this JDK keeps during a run. A row marked
*reduction* is a field reduced to "count > 0", the same reduction the portable-profile writer already applies
to branches (`share/compiler/portableProfiles.cpp:48-60`). Nothing here comes from comparing two runs.

## The two questions

- **JDK-independent**: the program, its input and its bytecode fix the value. JDK flags, the compilation
  policy and HotSpot's memory layout do not change it.
- **Same every run**: the same program, input, bytecode and JDK give the same value when run again. This is
  judged from the code (what writes the field, and when), not measured.
- **Shareable**: yes to both.

## Four things that affect every per-method field

1. **Profiling window.** The interpreter (`cpu/x86/interp_masm_x86.cpp`, `profile_*`) and C1 tier 2/3 code
   write the profile. C2 code does not (`share/opto` has no writer of profile cells). The interpreter starts
   profiling a method when `should_create_mdo` says so (`share/compiler/compilationPolicy.cpp:1057-1083`).
   That depends on `Tier0ProfilingStartPercentage` and is postponed while C2's queue is long (line 1078).
   Profiling ends when C2 code replaces the method. C2 compiles in background threads
   (`BackgroundCompilation` true, `cpu/x86/c2_globals_x86.hpp:33`). So the window depends on JDK policy and on
   timing. Counts depend on both. A "seen at least once" fact changes only if the rare event falls outside
   the window.
2. **Lost updates.** Counter increments are plain adds without a lock (`cpu/x86/interp_masm_x86.cpp:1281,
   1290`), so threads running the same code can lose increments.
3. **Keyed by bci.** Every per-bytecode entry is keyed by bytecode index. The profile is recorded on the same
   class files that are released in the jar, and it ships with that jar, so each bci points to the same
   bytecode downstream. A tool that rewrites method bodies after the build (an instrumenting agent, an
   obfuscator) would break this.
4. **Class names.** A hidden class (lambda proxy, `LambdaForm`) gets its `Klass` address in its name
   (`share/classfile/classFileParser.cpp:5654`, `mangle_hidden_class_name`, `p2i(ik)`), which changes every
   run. JDK-internal classes (`jdk.internal.*`, `java.lang.invoke.*`) differ between JDK versions.

## MethodData: per-bytecode entries

Which bytecode gets which entry: `share/oops/methodData.cpp:731-787`.

| field | bytecodes | what it records | JDK-indep. | same every run | shareable |
|---|---|---|---|---|---|
| branch direction: always / never / mixed (*reduction* of `BranchData` taken, not_taken) | `if*` | whether each side ran | yes | yes, except at the window edge | **yes** |
| branch taken % (ratio of `BranchData` counts) | `if*` | share of executions that jumped | yes | no: both counts depend on the window | weak |
| `BranchData` taken, not_taken | `if*` | execution counts | no (window) | no | no |
| `JumpData` taken | `goto`, `jsr` | count; `goto` always jumps | no | no | no |
| `CounterData` count | `invokestatic`, `invokespecial`, `invokedynamic` | calls from this site | no | no | no |
| call site reached (*reduction* of `CounterData` count) | same | the call ran at least once | yes | yes, except at the window edge | yes |
| `ReceiverTypeData` classes, site with ≤ 2 classes (count = 0) | `checkcast`, `instanceof`, `aastore` | every class seen at the check | yes for app classes | yes | **yes** |
| `ReceiverTypeData` classes, site with > 2 classes | same | the first 2 classes seen; later ones only bump count (`interp_masm_x86.cpp:1555-1570`) | no: width is `TypeProfileWidth`=2 (`share/runtime/globals.hpp:1346`) | no: arrival order | no |
| `VirtualCallData` classes, ≤ 2 classes | `invokevirtual`, `invokeinterface` | every receiver class seen | yes for app classes | yes | **yes** |
| `VirtualCallData` classes, > 2 classes | same | first 2 receiver classes | no | no | no |
| row counts, `count` (overflow; also null receivers at calls, `interp_masm_x86.cpp:1443`) | type checks, virtual calls | counts | no | no | no |
| `null_seen` flag | `checkcast`, `instanceof`, `aastore` only (`cpu/x86/templateTable_x86.cpp:1102, 3711, 3766`; C1 `cpu/x86/c1_LIRAssembler_x86.cpp:1335, 1455`) | a null reached the check | yes | yes, except at the window edge | **yes** |
| `MultiBranchData` per-case and default counts | `tableswitch`, `lookupswitch` | counts | no | no | no |
| switch case hit (*reduction* of per-case count) | same | which cases ran at least once | yes; case order follows javac's lowering (string and enum switches) | yes, except at the window edge | yes |
| `CallTypeData` / `VirtualCallTypeData` argument and return types | invokes | class of each argument and of the return value, with `null_seen` and `type_unknown` bits (`share/oops/methodData.hpp:716-720`) | no: with `TypeProfileLevel`=111 (`cpu/x86/globals_x86.hpp:81`; meaning at `globals.hpp:1104-1108`), only JSR 292 sites, i.e. mostly `LambdaForm` and hidden classes | no (hidden-class names) | no; yes for app classes if recorded with `TypeProfileLevel=222` |
| `ParametersTypeData` | method entry | class of each parameter | same as above (the X digit of `TypeProfileLevel`) | same | same |
| `RetData` rows | `ret` | jsr return targets; `jsr` is not allowed in class files of version 51 or later (JVMS 4.9.1) | – | – | no (absent from modern code) |
| displacement (`JumpData`, `BranchData`, `MultiBranchData`) | jumps, switches | jump offset | read from the bytecode | yes | no: nothing to share |
| entry tag (kind) | all | which entry type the bytecode got | no: `TypeProfileCasts`, `TypeProfileLevel` | yes | no |
| `trap_state` [recompile:1, reason:31] (`methodData.hpp:133-141`) | any | which deoptimization happened here (`share/runtime/deoptimization.cpp:2467, 2588`) | no: follows C2's speculation | no | no |
| `exception_handler_entered` (`methodData.hpp:522`) | each exception handler | the handler ran at least once (`share/interpreter/interpreterRuntime.cpp:567`, `share/runtime/sharedRuntime.cpp:839`, `deoptimization.cpp:2509`) | yes | yes, except at the window edge | yes |
| `deprecated_method_callsite` (`methodData.hpp:523`) | calls | set by JFR (`share/jfr/support/jfrMethodData.cpp`) | no | – | no |
| `exception_seen` (`methodData.hpp:524-527`) | any | JVMCI only, unused with C2 | – | – | no |
| `SpeculativeTrapData` | invokes | method of a failed C2 type speculation | no | no | no |
| `ArgInfoData` | per method | arguments C2's escape analyser saw modified | no: C2's analysis of the bytecode | yes | no |

## MethodData: per-method header (`share/oops/methodData.hpp:2009-2145`)

| field | what it records | shareable, why not |
|---|---|---|
| `_invocation_counter`, `_backedge_counter` (2115-2117) | calls and loop back-edges in profiled code | no: counts, window |
| `_invocation_counter_start`, `_backedge_counter_start` (2119-2120) | counters when profiling began | no: policy, timing |
| `_compiler_counters`: decompiles, recompiles, traps, trap history per reason (2041-2103) | C2 deoptimization history | no: JIT history |
| `_tenure_traps` (2121) | trap count | no: JIT history |
| `_invoke_mask`, `_backedge_mask` (2122-2123) | how often the policy is notified | no: JDK flags |
| `_eflags`, `_arg_local`, `_arg_stack`, `_arg_returned` (2106-2109) | C2 escape-analysis results | no: computed from the bytecode by the JDK |
| `_num_loops`, `_num_blocks` (2127) | loops and blocks, from the first C1 compile | no: read from the bytecode |
| `_would_profile` (2131) | whether the method has anything to profile | no: read from the bytecode |
| `_hint_di`, `_size`, `_data_size`, `_parameters_type_data_di`, `_exception_handler_data_di` | layout and lookup cache | no: internal |
| `_failed_speculations`, `_jvmci_ir_size` (2135) | JVMCI only | no |

## MethodCounters (`share/oops/methodCounters.hpp:45-64`)

| field | what it records | shareable, why not |
|---|---|---|
| `_invocation_counter`, `_backedge_counter` | interpreter calls and back-edges | no: counts; C1 tier 1 and C2 do not count |
| `_prev_time`, `_rate`, `_prev_event_count` | event rate per millisecond | no: wall-clock time |
| `_invoke_mask`, `_backedge_mask` | notification frequency | no: JDK flags |
| `_interpreter_throwout_count` | exits by exception while interpreted | no: count |
| `_number_of_breakpoints` | debugger breakpoints | no |
| `_highest_comp_level`, `_highest_osr_comp_level` | highest tier reached | no: JIT policy, timing |

## TrainingData, kept for the AOT cache (`share/oops/trainingData.hpp`)

| field | what it records | shareable, why not |
|---|---|---|
| MethodTrainingData `_last_toplevel_compiles`, `_highest_top_level`, `_level_mask`, `_was_toplevel` (729-734) | which tiers compiled the method | no: JIT history |
| MethodTrainingData `_final_profile`, `_final_counters` (736-737) | the MethodData and MethodCounters at the end of the run | as for those fields above |
| CompileTrainingData `_level`, `_compile_id` (530-531) | tier and order of one compile | no: JIT history, timing |
| CompileTrainingData `_init_deps` (534) | classes one compile assumed initialized | no: JIT decision |
| CompileTrainingData `_ci_records` (638; only `inline_instructions_size`, 622-623) | memoized compiler queries | no: computed from the bytecode by the JDK |
| KlassTrainingData `_comp_deps` (436) | compiles that depend on the class | no: JIT history |
| class initialized during the run (`notice_fully_initialized`, `share/oops/trainingData.cpp:443`) | the class finished `<clinit>` | yes for app classes; init order can vary with threads |

## Outside the method profile

| fact | how to print it | shareable |
|---|---|---|
| loaded classes | `-XX:DumpLoadedClassList` (`share/cds/cds_globals.hpp:79`) | yes for app and stable JDK classes; no for hidden classes |
| methods with a profile | the portable writer lists methods that were compiled or have MethodData (`portableProfiles.cpp:25-26`) | the list is cut by the policy: a method interpreted a few times has neither, so the edge of the list depends on the JDK and the run |

## Shortlist: shareable, per the two questions

1. Branch direction: always / never / mixed. Already written.
2. `null_seen` at `checkcast`, `instanceof` and `aastore`. Already written.
3. Classes at type checks and virtual calls, at sites with at most `TypeProfileWidth` classes (count = 0). Names
   only, and only non-hidden classes.
4. Exception handler entered.
5. Call site reached, and switch case hit. Same reduction as (1).
6. Initialized classes and loaded classes, for app classes.

Weak: branch taken % (a ratio of two window-dependent counts).

If recorded with `-XX:TypeProfileLevel=222`: argument, return and parameter classes at app call sites, names only.

## Printing in one run

- Printing in one run: `-XX:+PrintMethodData` (diagnostic, `share/runtime/globals.hpp:1199`) prints every
  MethodData at exit. `-XX:+AOTPrintTrainingInfo` (`share/cds/cds_globals.hpp:144`) exists for TrainingData,
  but I have not checked what it prints.
