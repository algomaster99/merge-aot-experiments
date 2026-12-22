import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Arrays;
import java.util.Comparator;
import java.util.Locale;
import java.util.stream.Stream;

/**
 * Runs one DaCapo batik iteration as org.dacapo.harness.Batik does
 * (new org.apache.batik.apps.rasterizer.Main(args).execute()), with batik on the application class path.
 *
 * usage: BatikDirect SCRATCH_DIR ARGS...
 * ARGS are batik's arguments for one size from DaCapo's META-INF/cnf/batik.cnf.
 */
public final class BatikDirect {
  public static void main(String[] a) throws Exception {
    // Set by DaCapo's TestHarness before it loads the benchmark.
    Locale.setDefault(Locale.of("en", "AU"));
    System.setProperty("java.awt.headless", "true");
    // Fresh scratch directory for the rendered PNGs.
    Path scratch = Path.of(a[0]);
    if (Files.exists(scratch)) {
      try (Stream<Path> s = Files.walk(scratch)) {
        s.sorted(Comparator.reverseOrder()).forEach(p -> p.toFile().delete());
      }
    }
    Files.createDirectories(scratch);
    String[] args = Arrays.copyOfRange(a, 1, a.length);
    long start = System.nanoTime();
    new org.apache.batik.apps.rasterizer.Main(args).execute();
    System.err.println("iteration_ms=" + (System.nanoTime() - start) / 1_000_000);
    System.exit(0);
  }
}
