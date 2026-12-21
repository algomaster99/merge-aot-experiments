# DaCapo 23.11-MR2 subjects: included and excluded

A subject is a DaCapo benchmark plus the project it is built from. The project's own unit tests give the
test profile, and the benchmark's `small` and `default` sizes give the workload profiles. Everything runs on
stock JDK 25.

Inclusion criteria:
1. The DaCapo workload runs on stock JDK 25 with the stock harness and without changes to the benchmark jars.
2. The project has its own unit test suite, separate from the benchmark, that exercises the code the workload runs.
3. The tests run most (more than half) of the project's methods that the `default` workload runs: "methods covered"
   for the T–D pair in the invariance report, which prints the verdict (`invariance.py`, `MIN_COVERED`).

Tests that are the benchmark itself, or the source of it, are not counted (e.g. sunflow's `BenchmarkTest`,
Eclipse JDT's performance tests).

## Excluded

| benchmark | project | criterion | evidence |
|---|---|---|---|
| cassandra | Cassandra 1ba458c (pre-5.1) | 1 | The harness exits on JDK ≥ 17 unless `-Djava.security.manager=allow`, which JDK 24+ rejects (JEP 486). Running it needs a patched `ThreadAwareSecurityManager` in the benchmark jar, a launcher and extra `--add-opens`. |
| tradebeans | DayTrader svn-1904225 on WildFly 26.1.3 | 1 | The harness exits: "Wildfly 26 is incompatible with Java versions higher than 21". |
| tradesoap | DayTrader svn-1904225 on WildFly 26.1.3 | 1 | Same as tradebeans. |
| h2o | h2o-3 3.42.0.2 | 1 | h2o refuses Java > 17 ("Only Java versions 8-17 are supported"); it runs only with its override `-Dsys.ai.h2o.debug.allowJavaVersions=25`. |
| sunflow | Sunflow 0.07.2 | 2 | No unit tests. The only test class, `org.sunflow.system.BenchmarkTest`, is the rendering benchmark the workload runs. |
| avrora | Avrora cvs-20131011 (git import 33d/avrora `2d3eb25`) | 3 | Its own regression suites (interpreter, probes, disassembler, interrupts, timers, jintgen `.tst` files) and JUnit tests run 0.31 of the 649 avrora methods with MethodData in DaCapo avrora default. None of the sensor-network simulation the workload runs is covered: `avrora.sim.radio` 0 of 62, `avrora.sim.platform` 0 of 47, `avrora.sim.mcu` 19 of 78. Measured locally on JDK 25, 2026-12-21; recording script on fork algomaster99/avrora branch `dacapo-invariance`. |
| graphchi | graphchi-java 0.2.2 (`e5136d5`) | 3 | Its 30 JUnit tests (vertex and data-converter classes) run 15 of the 40 `edu.cmu.graphchi.` methods with MethodData in DaCapo graphchi default (0.38; small: 15 of 32). Measured locally on JDK 25 against DaCapo's graphchi jar, 2026-12-21. |

## Included

| benchmark(s) | project | version (DaCapo) | tests | PR |
|---|---|---|---|---|
| zxing | zxing | 3.5.2, `e86cde8` | JUnit, `core` + `javase` | #43 |
| fop | Apache FOP | 2.8 + DaCapo's fop.patch | JUnit, fop-events + fop-core | #45 |
| batik | Apache Batik | 1.16 | JUnit, batik-util + batik-test-old (regard.xml suites) | #46 |
| biojava | BioJava | 7.0.2 + DaCapo's biojava.patch | JUnit, biojava-core + biojava-aa-prop | #47 |
| pmd | PMD | 6.55.0 + DaCapo's pmd.patch | JUnit, pmd-core + pmd-java (+ pmd-test, pmd-test-schema) | #48 |

Criterion 3 is checked by each PR's CI report ("Inclusion" line). Other candidates are being set up: eclipse,
h2, jme, jython, kafka, luindex + lusearch (Lucene 9.7.0), spring, tomcat and xalan.
