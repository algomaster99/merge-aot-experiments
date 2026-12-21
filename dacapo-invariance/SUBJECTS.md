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

## Included

| benchmark(s) | project | version (DaCapo) | tests | PR |
|---|---|---|---|---|
| zxing | zxing | 3.5.2, `e86cde8` | JUnit, `core` + `javase` | #43 |

Other candidates are being set up: avrora, batik, biojava, eclipse, fop, graphchi, h2, jme, jython, kafka,
luindex + lusearch (Lucene 9.7.0), pmd, spring, tomcat and xalan.
