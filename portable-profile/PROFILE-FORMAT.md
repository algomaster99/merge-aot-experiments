# What the portable profile records

An excerpt of the profile of zxing's own tests (two methods, some facts left out):

```
com/google/zxing/oned/rss/RSS14Reader.decodePair(Lcom/google/zxing/common/BitArray;ZILjava/util/Map;)Lcom/google/zxing/oned/rss/Pair;
    @14 call freq=often                                                   (1)
    @21 branch taken=99%                                                  (2)
    @33 virtual_call freq=sometimes classes=java/util/EnumMap             (1) (3)
    @38 type_check null=yes                                               (4)
com/google/zxing/aztec/encoder/State.endBinaryShift(I)Lcom/google/zxing/aztec/encoder/State;
    @25 virtual_call freq=sometimes classes=many dominant=com/google/zxing/aztec/encoder/SimpleToken   (1) (3) (5)
```

A line without `@` is a method. `@14` is the index of a bytecode in it, followed by the kind of bytecode and its facts.

| | fact | example | what C2 decides with it | basis |
|---|---|---|---|---|
| 1 | call frequency | `freq=often`, `sometimes`, `rarely` | whether to inline the call | Inlining gains most from profile data: 31% (DaCapo), 48% (SPEC), 28% (ScalaBench) [1, §5.4] |
| 2 | branch share | `taken=always`, `never`, `99%` | which path to optimize, code layout | "branch-taken counts" are profile data [1, §5.3.2] |
| 3 | classes seen | `classes=java/util/EnumMap`, `classes=many` | which class to expect (`UseTypeProfile`) | The optimization that gains most after inlining [1, §5.4] |
| 4 | null seen | `null=yes` | whether a type check must handle null | Read at profile sites 6 and 38 of the authors' C2 [2]; not named in the paper |
| 5 | dominant class | `dominant=.../SimpleToken` | which class to inline although others were seen | Ours, for 1 and 3; HotSpot's `TypeProfileMajorReceiverPercent` (90%) |

A branch, call or type check without a line did not run in the tests.

Left out: trap history (specific to one JIT), and switch cases and exception handlers (no profile site in [2]). The
archive dump gives switches and handlers neutral values, so that C2 does not take them as never run.

Levels instead of counts: code quality hardly improves beyond 1,000 executions of a method (DaCapo, ScalaBench) or
5,000 (SPEC) [1, §5.2]. The limits between the levels are HotSpot's inlining limits.

[1] A. W. Wade, P. A. Kulkarni, M. R. Jantz. *Exploring Impact of Profile Data on Code Quality in the HotSpot JVM.*
ACM Trans. Embedd. Comput. Syst., 2019.
[2] The paper's source: https://github.com/aprilwade/tecs20-sources

Writer and reader: `src/hotspot/share/compiler/portableProfiles.{hpp,cpp}` in
[algomaster99/jdk](https://github.com/algomaster99/jdk/tree/aot-portable-profile), branch `aot-portable-profile`.
