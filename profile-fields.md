# What one JVM run records per method, and which of it is shareable

The format of the exported facts, with examples: [portable-profile/PROFILE-FORMAT.md](portable-profile/PROFILE-FORMAT.md).

JDK: `~/Desktop/tools/jdk`, branch `aot-portable-profile` at `0fec7231144` (JDK 25 GA plus the portable
profile). Paths are under `src/hotspot/`; the field tables link to upstream `jdk-25+36`. Every row is a field
that this JDK keeps during a run. The writer is `share/compiler/portableProfiles.cpp`.
Nothing here comes from comparing two runs.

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

## Fields, structure by structure

✅ exported, ❌ rejected, ➖ bookkeeping (no profile data to share). Links go to the upstream JDK at tag
[`jdk-25+36`](https://github.com/openjdk/jdk/tree/jdk-25%2B36), the base of the portable-profile branch. A field is
exported if it depends only on the program, is the same every run (up to the window edge, above), and is read at one
of the profile sites that Wade et al. mark in their C2 ("the paper", see the format page).

## `oops/methodData.hpp`: per-bytecode records

### [`DataLayout`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L78): the header of every record

| field | exported | reason |
|---|---|---|
| [`_tag`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L92) | ➖ | Record type. The JVM that reads the profile picks it from the bytecode and its own flags; the number can change between JDKs. The profile's kind word (`branch`, `type_check`, ...) already says what is needed |
| [`_flags`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L93) | ✅ by name | Holds the `BitData` flags below. Only `null_seen` is exported, by name; the raw byte is not, because bit positions can change between JDKs and it also holds JFR and JVMCI bits |
| [`_bci`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L94) | ✅ | The `@12` at the start of each fact |
| [`_traps`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L95) | ❌ | Which deoptimizations happened: JIT history |

### [`BitData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L514): yes/no flags

| field | exported | reason |
|---|---|---|
| [`null_seen_flag`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L521) | ✅ `null=yes` | Stable; tells C2 whether null reached a type check |
| [`exception_handler_entered_flag`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L522) | ❌ | No profile site in the paper's C2. The importer marks every handler entered, or C2 would replace the `catch` block with a trap |
| [`deprecated_method_callsite_flag`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L523) | ❌ | [Set by JFR](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/jfr/support/jfrMethodData.cpp#L66) to report a call to a `@Deprecated` method once; C2 does not use it |
| [`exception_seen_flag`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L526) | ❌ | Only for JVMCI compilers |

### [`CounterData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L579): static, special and dynamic calls

| field | exported | reason |
|---|---|---|
| [`count_off`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L584) | ✅ as a level | The number changes every run; how often the call ran per invocation (`freq=often`, `sometimes` or `rarely`) should mostly not. The levels split at C2's `InlineFrequencyRatio` (0.25) and `MinInlineFrequencyRatio` (0.0085) |

### [`JumpData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L632): `goto`

| field | exported | reason |
|---|---|---|
| [`taken_off_set`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L637) | ❌ | Changes every run, and `goto` always jumps |
| [`displacement_off_set`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L638) | ❌ | Already in the bytecode |

### [`BranchData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1528): `if`

| field | exported | reason |
|---|---|---|
| [`taken_off_set`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L637) (inherited) | ✅ simplified | The raw counts change every run, so the two become the share taken: `taken=always`, `never` or a percentage, which varies a little |
| [`not_taken_off_set`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1533) | ✅ simplified | Same |

### [`TypeEntries`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L704): argument, return and parameter types

Used by [`CallTypeData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1006), [`VirtualCallTypeData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1293) and [`ParametersTypeData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1771).

| field | exported | reason |
|---|---|---|
| [`TypeStackSlotEntries`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L799) (argument or parameter class) | ❌ | By default ([`TypeProfileLevel`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/runtime/globals.hpp#L1104) = 111 on x86) mostly recorded for lambda code, whose class names change every run |
| [`ReturnTypeEntry`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L893) (return class) | ❌ | Same |
| [`null_seen`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L716) | ❌ | Same; not the `BitData` flag |
| [`type_unknown`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L718) | ❌ | Same |

### [`ReceiverTypeData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1151): `checkcast`, `instanceof`, `aastore`

| field | exported | reason |
|---|---|---|
| [`receiver0_offset`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1156) (class) | ✅ if ≤ 2 classes | Stable. With more than [`TypeProfileWidth`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/runtime/globals.hpp#L1346) (2), only the first to arrive are kept, so the site is written as `classes=many`; so is a site that saw a hidden class |
| [`count0_offset`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1157) (count per class) | ❌ raw | Changes every run. Used to name the class with at least 90% of a call's runs (`dominant=`, `TypeProfileMajorReceiverPercent`) |
| [`count_off`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L584) (inherited) | ❌ raw | Changes every run. Used to detect "more than 2 classes" and for a call's level |

### [`VirtualCallData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1260): virtual and interface calls

Adds no fields. The `ReceiverTypeData` rows apply; C2 uses the classes to choose what to inline. Each line also has the call's level (`freq=`), as for `CounterData`, and `dominant=` if one of many classes had nearly all runs.

### [`RetData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1438): the old `ret` bytecode

| field | exported | reason |
|---|---|---|
| [`bci0_offset`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1441), [`count0_offset`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1442), [`displacement0_offset`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1443) | ❌ | Class files since version 51 (Java 7) cannot use it |

### [`MultiBranchData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1653): `switch`

| field | exported | reason |
|---|---|---|
| [`default_count_off_set`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1658) | ❌ | No profile site in the paper's C2. The importer gives every case the same count, or C2 would take the cases as never run |
| [`relative_count_off_set`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1663) (per case) | ❌ | Same |
| [`default_disaplacement_off_set`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1659), [`relative_displacement_off_set`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1664) | ❌ | Already in the bytecode |

### `ArgInfoData` and `SpeculativeTrapData`

| field | exported | reason |
|---|---|---|
| [`ArgInfoData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1742) (modified arguments) | ❌ | C2 works it out from the bytecode |
| [`speculative_trap_method`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1855) | ❌ | A failed C2 guess: JIT history |

## `oops/methodData.hpp`: per-method records

### [`CompilerCounters`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2037)

| field | exported | reason |
|---|---|---|
| [`_nof_decompiles`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2041), [`_nof_overflow_recompiles`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2042), [`_nof_overflow_traps`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2043), [`_trap_hist`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2048) | ❌ | JIT history |

### [`MethodData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L1991)

| field | exported | reason |
|---|---|---|
| [`_method`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2003) | ✅ as a name | The method line |
| [`_compiler_counters`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2103) | ❌ | The table above |
| [`_eflags`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2106), [`_arg_local`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2107), [`_arg_stack`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2108), [`_arg_returned`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2109) | ❌ | Escape analysis; computed from the bytecode |
| [`_invocation_counter`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2115), [`_backedge_counter`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2117) | ❌ | Change every run; the importer sets its own invocation count |
| [`_invocation_counter_start`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2119), [`_backedge_counter_start`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2120) | ❌ | Depend on when profiling began |
| [`_tenure_traps`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2121) | ❌ | JIT history |
| [`_invoke_mask`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2122), [`_backedge_mask`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2123) | ❌ | Come from JVM flags |
| [`_num_loops`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2127), [`_num_blocks`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2128), [`_would_profile`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2131) | ❌ | Computed from the bytecode |
| [`_failed_speculations`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2135), [`_jvmci_ir_size`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2136) | ❌ | JVMCI only |
| [`_size`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2006), [`_hint_di`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2009), [`_extra_data_lock`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2011), [`_data_size`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2140), [`_parameters_type_data_di`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2145), [`_exception_handler_data_di`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodData.hpp#L2148) | ➖ | Memory layout, lookup cache, lock |

## `oops/methodCounters.hpp`

### [`MethodCounters`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L35)

| field | exported | reason |
|---|---|---|
| [`_invocation_counter`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L45), [`_backedge_counter`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L46), [`_prev_event_count`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L56) | ❌ | Change every run |
| [`_prev_time`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L52), [`_rate`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L53) | ❌ | Clock time and machine speed |
| [`_invoke_mask`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L54), [`_backedge_mask`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L55) | ❌ | Come from JVM flags |
| [`_interpreter_throwout_count`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L58) | ❌ | Raw count |
| [`_number_of_breakpoints`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L61) | ❌ | Debugger only |
| [`_highest_comp_level`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L63), [`_highest_osr_comp_level`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/methodCounters.hpp#L64) | ❌ | JIT history |

## `oops/trainingData.hpp`

### [`KlassTrainingData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L423)

| field | exported | reason |
|---|---|---|
| [`_comp_deps`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L436) | ❌ | Compiles that depend on this class: JIT history |
| [`_holder`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L433), [`_holder_mirror`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L434) | ➖ | Links to the class |
| [class was initialized](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.cpp#L443) (an event, not a field) | not yet | Shareable for app classes, but a fact about a class, not part of the method profile |

### [`CompileTrainingData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L520)

| field | exported | reason |
|---|---|---|
| [`_level`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L530), [`_compile_id`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L531) | ❌ | Tier and order of one compile: JIT history |
| [`_init_deps`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L534) | ❌ | Depends on what the JIT chose to compile |
| [`_ci_records`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L638) | ❌ | Cached compiler answers; the JDK recomputes them |
| [`_method`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L529), [`_init_deps_left`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L536) | ➖ | Link to the method; runtime countdown |

### [`MethodTrainingData`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L720)

| field | exported | reason |
|---|---|---|
| [`_last_toplevel_compiles`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L731), [`_highest_top_level`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L732), [`_level_mask`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L733), [`_was_toplevel`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L734) | ❌ | Which tiers compiled the method: JIT history |
| [`_final_counters`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L736) | ❌ | Points to a `MethodCounters` |
| [`_final_profile`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L737) | see `MethodData` | Points to a `MethodData`; the importer fills this one |
| [`_klass`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L729), [`_holder`](https://github.com/openjdk/jdk/blob/jdk-25%2B36/src/hotspot/share/oops/trainingData.hpp#L730) | ➖ | Links to the class and method |

## Outside the method profile

| fact | how to print it | shareable |
|---|---|---|
| loaded classes | `-XX:DumpLoadedClassList` (`share/cds/cds_globals.hpp:79`) | yes for app and stable JDK classes; no for hidden classes |
| methods with a profile | the portable writer lists methods that were compiled or have MethodData (`collect_executed` in `portableProfiles.cpp`) | the list is cut by the policy: a method interpreted a few times has neither, so the edge of the list depends on the JDK and the run |

## Not exported yet

- Argument, return and parameter classes at app call sites: need recording with `-XX:TypeProfileLevel=222`.
- Initialized classes, for app classes. Loaded classes are already recorded separately, as the class list.

## Printing in one run

- Printing in one run: `-XX:+PrintMethodData` (diagnostic, `share/runtime/globals.hpp:1199`) prints every
  MethodData at exit. `-XX:+AOTPrintTrainingInfo` (`share/cds/cds_globals.hpp:144`) exists for TrainingData,
  but I have not checked what it prints.
