import java.io.File;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Comparator;
import java.util.stream.Stream;

/**
 * Runs one DaCapo xalan iteration as org.dacapo.harness.Xalan does, but with Xalan on the application class path (the
 * harness loads it through DacapoClassLoader, which archives do not serve).
 *
 * usage: XalanDirect DATA SCRATCH RUNS   (RUNS is a size's argument in DaCapo's META-INF/cnf/xalan.cnf)
 */
public final class XalanDirect {
  public static void main(String[] a) throws Exception {
    File scratch = new File(a[1]);
    deleteTree(scratch.toPath());
    Files.createDirectories(scratch.toPath());
    org.dacapo.xalan.XSLTBench bench = new org.dacapo.xalan.XSLTBench(new File(a[0]), scratch);
    // One worker per CPU, as xalan's per_cpu thread model.
    bench.createWorkers(Runtime.getRuntime().availableProcessors(), Integer.parseInt(a[2]));
    long start = System.nanoTime();
    bench.doWork();
    System.out.println("Normal completion.");
    System.err.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);
  }

  private static void deleteTree(Path p) throws IOException {
    if (!Files.exists(p)) {
      return;
    }
    try (Stream<Path> s = Files.walk(p)) {
      for (Path f : (Iterable<Path>) s.sorted(Comparator.reverseOrder())::iterator) {
        Files.delete(f);
      }
    }
  }
}
