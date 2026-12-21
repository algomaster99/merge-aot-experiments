# DaCapo 23.11-MR2 subjects: included and excluded

A subject is a DaCapo benchmark plus the project it is built from. The project's own unit tests give the
profile, and every workload size of the benchmark is timed with it. Everything runs on JDK 25.

Inclusion criteria:
1. The project is a Maven project released on Maven Central. These are the six DaCapo applications SBOM.exe
   selected (Sharma et al., arXiv:2407.00246): batik, biojava, fop, zxing, pmd and h2.
2. The DaCapo workload runs on stock JDK 25 with the stock harness.
3. The project has its own unit test suite, separate from the benchmark, that exercises the code the workload runs.
4. The tests run most (more than half) of the project's methods that the `default` workload runs: of the project's
   methods with MethodData in the `default` workload, the share that also have MethodData in the tests.

Both profiles come from the same bytecode, as in the zxing experiment: the fork at DaCapo's version (plus DaCapo's
patch) is built once with Maven on JDK 25, the tests run those classes, and the same classes replace the project's
classes in DaCapo's jar before the workload runs. Profiles are keyed by bytecode index, and
DaCapo compiled its jars with JDK 8 or 11 (e.g. 382 of 2548 fop classes differ from a JDK 25 build).

Tests that are the benchmark itself, or the source of it, are not counted (e.g. sunflow's `BenchmarkTest`,
Eclipse JDT's performance tests).

## Excluded

| benchmark | project | criterion | evidence |
|---|---|---|---|
| cassandra | Cassandra 1ba458c (pre-5.1) | 1, 2 | The harness exits on JDK ≥ 17 unless `-Djava.security.manager=allow`, which JDK 24+ rejects (JEP 486). Running it needs a patched `ThreadAwareSecurityManager` in the benchmark jar, a launcher and extra `--add-opens`. |
| tradebeans | DayTrader svn-1904225 on WildFly 26.1.3 | 1, 2 | The harness exits: "Wildfly 26 is incompatible with Java versions higher than 21". |
| tradesoap | DayTrader svn-1904225 on WildFly 26.1.3 | 1, 2 | Same as tradebeans. |
| h2o | h2o-3 3.42.0.2 | 1, 2 | h2o refuses Java > 17 ("Only Java versions 8-17 are supported"); it runs only with its override `-Dsys.ai.h2o.debug.allowJavaVersions=25`. |
| sunflow | Sunflow 0.07.2 | 1, 3 | No unit tests. The only test class, `org.sunflow.system.BenchmarkTest`, is the rendering benchmark the workload runs. |
| avrora | Avrora cvs-20131011 (git import 33d/avrora `2d3eb25`) | 1, 4 | Its own regression suites (interpreter, probes, disassembler, interrupts, timers, jintgen `.tst` files) and JUnit tests run 0.31 of the 649 avrora methods with MethodData in DaCapo avrora default. None of the sensor-network simulation the workload runs is covered: `avrora.sim.radio` 0 of 62, `avrora.sim.platform` 0 of 47, `avrora.sim.mcu` 19 of 78. Measured locally on JDK 25, 2026-12-21; recording script on fork algomaster99/avrora branch `dacapo-invariance`. |
| graphchi | graphchi-java 0.2.2 (`e5136d5`) | 1, 4 | Its 30 JUnit tests (vertex and data-converter classes) run 15 of the 40 `edu.cmu.graphchi.` methods with MethodData in DaCapo graphchi default (0.38; small: 15 of 32). Measured locally on JDK 25 against DaCapo's graphchi jar, 2026-12-21. |
| pmd | PMD 6.55.0 | 2 | Cannot be built with everything on JDK 25: `pmd-core` compiles with `<release>7</release>`, and JDK 25's javac rejects it ("release version 7 not supported", minimum 8). Overriding `-Djava.version=8` is stopped by the Maven enforcer (`enforce-versions`). Earlier CI (run 50834199168) built it on JDK 17 instead, which breaks the same-bytecode rule. |
| eclipse | Eclipse JDT 4.27 | 1 | Built with Tycho; the tests ship as prebuilt test bundles. Set up as draft PR #52. |
| jme | jMonkeyEngine 3 | 1 | Gradle build. Set up as draft PR #49. |
| jython | Jython 2.7.3 | 1 | Ant build. |
| kafka | Kafka 3.3.1 | 1 | Gradle build. Set up as draft PR #53. |
| luindex, lusearch | Lucene 9.7.0 | 1 | Gradle build. Set up as draft PR #50. |
| spring | spring-petclinic `89f7b4e` | 1 | Maven, but not released on Maven Central. |
| tomcat | Tomcat 10.1.11 | 1 | Ant build. |
| xalan | Xalan-J 2.7.2 | 1 | Ant build. Set up as draft PR #51. |

## Included

| benchmark(s) | project | version (DaCapo) | tests | PR |
|---|---|---|---|---|
| zxing | zxing | 3.5.2, `e86cde8` | JUnit, `core` + `javase` | #43 |
| fop | Apache FOP | 2.8 + DaCapo's fop.patch | JUnit, fop-events + fop-core | #45 |
| batik | Apache Batik | 1.16 | JUnit, batik-util + batik-test-old (regard.xml suites) | #46 |
| biojava | BioJava | 7.0.2 + DaCapo's biojava.patch | JUnit, biojava-core + biojava-aa-prop | #47 |
| h2 | H2 Database | 2.2.220 + DaCapo's h2.patch | JUnit, `TestAllJunit` (TestAll ci) in one JVM | #54 |

Sizes not timed in CI: h2 vlarge needs a 26 GB heap (DaCapo's minimum is 20.6 GB), more than the 16 GB RAM of a
standard GitHub runner; it can still be requested on a manual run. Sizes with long runs (batik large, h2 large)
are timed in their own job with fewer rounds to stay under the 6-hour job limit.

Criterion 4 was measured with the profile-invariance workflow (closed PR #44) in each subject PR's CI run; h2 measured
0.99 of 1481 `org.h2.` methods locally.
